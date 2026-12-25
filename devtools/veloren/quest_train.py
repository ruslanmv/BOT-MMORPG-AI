"""Train the quest player's walking network on the teacher's labels (GPU when there is one; development only).

python devtools/veloren/quest_train.py --data E:/.../r0 E:/.../r1 --out H:/.../walker-r1 --epochs 12
The check share is made of whole characters (files), never of single steps, so it is not next to training steps.
Every batch is turned and mirrored at random (8 ways): walking north is the same skill as walking west.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
import gentle  # noqa: E402
import quest_net as qn  # noqa: E402


def route_lesson(
    r: np.ndarray, s: np.ndarray, d: np.ndarray, jump: np.ndarray
) -> tuple:
    """From the teacher's planned route (N, 24, 3; 127 = empty): the cells it crosses on the patch, and a steadier step.

    The teacher's own next step points at the very next block and flickers; the first route block at least 1.8 m away
    says where the way really goes. Jumps keep the teacher's own direction."""
    n, half = len(r), qn.SIDE // 2
    on = r[:, :, 0] != 127
    x, y = r[:, :, 0].astype(int), r[:, :, 1].astype(int)
    inside = on & (abs(x) <= half) & (abs(y) <= half)
    mask = np.zeros((n, qn.SIDE, qn.SIDE), np.uint8)
    row = np.broadcast_to(np.arange(n)[:, None], on.shape)
    mask[row[inside], y[inside] + half, x[inside] + half] = 1
    ax, ay = x - s[:, 16, None], y - s[:, 17, None]
    far = on & (np.hypot(ax, ay) >= 1.8)
    k = far.argmax(1)
    use = far.any(1) & (jump == 0)
    a = np.arctan2(ay[np.arange(n), k], ax[np.arange(n), k])
    steady = np.round(a / (2 * np.pi) * qn.N_DIR).astype(int) % qn.N_DIR
    return mask, np.where(use, steady, d).astype(np.int8)


def load(folders: list) -> tuple:
    """All steps of some recordings. The route mask travels as bit 2 of `w`, bit 3 says whether there is a route."""
    parts = {k: [] for k in ("h", "w", "s", "d", "j", "v")}
    val = []  # steps without any ground (land not loaded yet) are left out
    for f in sorted(p for d in folders for p in Path(d).glob("b*.npz")):
        with np.load(f, allow_pickle=False) as z:
            ok = z["h"].reshape(len(z["d"]), -1).max(1) > -13
            n = int(ok.sum())
            got = {k: z[k][ok] for k in parts}
            if "r" in z.files:
                r = z["r"][ok]
                mask, got["d"] = route_lesson(r, got["s"], got["d"], got["j"])
                got["w"] = (
                    got["w"]
                    | (mask << 2)
                    | ((r[:, 1, 0] != 127).astype(np.uint8)[:, None, None] << 3)
                )
            for k in parts:
                parts[k].append(got[k])
        bot = f"{f.parent.name}/{f.name.split('-')[0]}"
        val.append(
            np.full(n, int(hashlib.sha256(bot.encode()).hexdigest(), 16) % 10 == 0)
        )
    return {k: np.concatenate(v) for k, v in parts.items()}, np.concatenate(val)


def turn(h, w, s, d, k: int, mirror: bool):
    """Turn the scene by k quarter turns and optionally mirror east-west; labels turn with it. Tensors in, out."""
    import torch

    n = qn.N_DIR
    if mirror:  # x -> -x
        h, w = h.flip(2), w.flip(2)
        s = s.clone()
        s[:, [0, 4, 11, 16]] *= -1
        d = torch.where(d == n, d, (n // 2 - d) % n)
    if k:  # (x, y) -> (-y, x) k times; image rows are y, columns are x
        h, w = torch.rot90(h, -k, (1, 2)), torch.rot90(w, -k, (1, 2))
        s = s.clone()
        for a, b in ((0, 1), (4, 5), (11, 12), (16, 17)):
            for _ in range(k):
                x, y = s[:, a].clone(), s[:, b].clone()
                s[:, a], s[:, b] = -y, x
        d = torch.where(d == n, d, (d + k * n // 4) % n)
    return h, w, s, d


def main(argv=None) -> int:
    import torch
    import torch.nn.functional as F

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--start", default=None, help="continue from these weights")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    torch.set_num_threads(gentle.begin("training"))
    t0 = time.time()
    torch.manual_seed(a.seed)
    rnd = np.random.default_rng(a.seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    z, val = load(a.data)
    if not val.any():
        val[-max(1, len(val) // 10) :] = True
    t = {k: torch.from_numpy(v).to(dev) for k, v in z.items()}
    tr, va = (
        torch.from_numpy(np.flatnonzero(~val)).to(dev),
        torch.from_numpy(np.flatnonzero(val)).to(dev),
    )
    net = qn.make_net().to(dev)
    if a.start:
        net.load_state_dict(torch.load(a.start, map_location=dev, weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), a.lr, weight_decay=1e-4)
    steps = a.epochs * (len(tr) // a.batch + 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=steps)
    pos = t["j"][tr].float().mean().clamp(0.01, 0.99)
    pw = ((1 - pos) / pos).clamp(max=6.0)

    def loss_of(out, d, j, v):
        # neighbouring directions are nearly right: soft targets
        n = qn.N_DIR
        soft = torch.zeros(len(d), n + 1, device=dev)
        move = d < n
        i = torch.arange(len(d), device=dev)
        soft[i, d] = torch.where(move, 0.7, 1.0)
        m = i[move]
        soft[m, (d[move] + 1) % n] += 0.15
        soft[m, (d[move] - 1) % n] += 0.15
        return (
            -(soft * F.log_softmax(out[:, : n + 1], 1)).sum(1).mean()
            + 0.5
            * F.binary_cross_entropy_with_logits(out[:, -2], j.float(), pos_weight=pw)
            + 0.3 * F.binary_cross_entropy_with_logits(out[:, -1], v.float())
        )

    def check():
        net.eval()
        hit = near = jt = jp = jh = 0
        with torch.no_grad():
            for b in va.split(4096):
                out, d, j = (
                    net(t["h"][b], t["w"][b] & 3, t["s"][b]),
                    t["d"][b].long(),
                    t["j"][b] > 0,
                )
                c = out[:, : qn.N_DIR + 1].argmax(1)
                diff = (c - d).abs()
                diff = torch.minimum(diff, qn.N_DIR - diff)
                both = (c < qn.N_DIR) & (d < qn.N_DIR)
                hit += int((c == d).sum())
                near += int(((c == d) | (both & (diff <= 1))).sum())
                p = out[:, -2] > 0
                jt, jp, jh = (
                    jt + int(j.sum()),
                    jp + int(p.sum()),
                    jh + int((p & j).sum()),
                )
        return {"same": round(hit / len(va), 4), "within_22deg": round(near / len(va), 4),
                "jump_f1": round(2 * jh / max(1, jt + jp), 4)}  # fmt: skip

    hist, ten = [], torch.tensor(10.0, device=dev)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    save, first = out / "resume.pt", 0
    data_key = [str(d) for d in a.data] + [a.epochs, a.batch, len(tr)]
    if (
        save.exists()
    ):  # the PC went off in the middle: go on after the last finished epoch
        old = torch.load(save, map_location=dev, weights_only=True)
        if old["data"] == data_key:
            net.load_state_dict(old["net"])
            opt.load_state_dict(old["opt"])
            sched.load_state_dict(old["sched"])
            hist, first = old["hist"], old["epoch"]
            print(json.dumps({"resumed_after_epoch": first}), flush=True)
    for ep in range(first, a.epochs):
        net.train()
        tot = 0.0
        for b in tr[torch.randperm(len(tr), device=dev)].split(a.batch):
            h, w, s, d = turn(
                t["h"][b],
                t["w"][b],
                t["s"][b],
                t["d"][b].long(),
                int(rnd.integers(4)),
                bool(rnd.integers(2)),
            )
            out, drawn = net(h, w & 3, s, with_route=True)
            lesson, has = ((w >> 2) & 1).float(), ((w >> 3) & 1)[:, 0, 0].float()
            way = F.binary_cross_entropy_with_logits(
                drawn, lesson, pos_weight=ten, reduction="none"
            ).mean((1, 2))
            loss = loss_of(out, d, t["j"][b], t["v"][b]) + 3.0 * (way * has).mean()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += float(loss.detach()) * len(b)
            time.sleep(
                0.05
            )  # leave the GPU room to breathe: about half load instead of full
        hist.append({"epoch": ep + 1, "loss": round(tot / len(tr), 4), **check()})
        print(json.dumps(hist[-1]), flush=True)
        part = save.with_suffix(".part")
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(), "hist": hist,
                    "epoch": ep + 1, "data": data_key}, part)  # fmt: skip
        part.replace(save)  # never a half-written file
        gentle.rest()
    torch.save({k: v.cpu() for k, v in net.state_dict().items()}, out / "walker.pt")
    sha = hashlib.sha256((out / "walker.pt").read_bytes()).hexdigest()
    man = {"schema": "veloren-quest-walker.v1", "sha256": sha, "steps_train": len(tr), "steps_check": len(va),
           "data": [str(d) for d in a.data], "device": dev, "seconds": round(time.time() - t0, 1), "history": hist,
           "parameters": sum(p.numel() for p in net.parameters())}  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    save.unlink(missing_ok=True)
    print(
        json.dumps(
            {
                k: man[k]
                for k in (
                    "sha256",
                    "steps_train",
                    "steps_check",
                    "device",
                    "seconds",
                    "parameters",
                )
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
