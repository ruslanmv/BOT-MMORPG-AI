"""M1 student: learns to walk to the marker from the teacher's lessons, sees ONLY the picture (dev only).

Network: MobileNetV3-Small with a 3 x 3 picture map + causal TCN over the last 15 pictures (the design that passed
farming in the mission world, src/bot_mmorpg/plugins/mission/temporal.py). Outputs: how far to turn (7 steps from hard
left to hard right), walk or not, jump or not.

  python devtools/open_world/learn.py train --lessons DIR[,DIR] --out DIR [--epochs 8] [--init model.pt]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from bot_mmorpg.plugins.mission.temporal import CausalTCN, backbone  # noqa: E402

TURNS = np.array(
    [-40.0, -20.0, -8.0, 0.0, 8.0, 20.0, 40.0]
)  # degrees per decision, + = right
SIZE, CLIP = (96, 160), 16


def turn_class(deg):
    return np.abs(np.asarray(deg)[..., None] - TURNS).argmin(-1)


def to_input(frames):
    x = torch.as_tensor(np.ascontiguousarray(frames)).float().div_(255)
    lead = x.shape[:-3]
    x = x.reshape(-1, *x.shape[-3:]).permute(0, 3, 1, 2)
    x = F.interpolate(x, size=SIZE, mode="bilinear", align_corners=False)
    return x.reshape(*lead, 3, *SIZE)


class Walker(nn.Module):
    def __init__(self):
        super().__init__()
        self.backbone, nf = backbone("mnv3", grid=3)
        self.proj = nn.Sequential(nn.Linear(nf, 128), nn.ReLU())
        self.time = CausalTCN()
        self.turn, self.keys = nn.Linear(128, len(TURNS)), nn.Linear(128, 2)
        self.reset_stream()

    def forward(self, clips):  # (B, T, 3, H, W)
        b, t = clips.shape[:2]
        f = self.time(self.proj(self.backbone(clips.flatten(0, 1))).view(b, t, -1))
        return self.turn(f), self.keys(f)

    def reset_stream(self):
        self._cache = deque(maxlen=15)

    @torch.no_grad()
    def stream(self, rgb_small):
        self._cache.append(self.proj(self.backbone(to_input(rgb_small[None])))[0])
        f = self.time(torch.stack(list(self._cache))[None])[0, -1]
        t, k = self.turn(f), torch.sigmoid(self.keys(f))
        return float(TURNS[int(t.argmax())]), bool(k[0] > 0.5), bool(k[1] > 0.5)


def load(dirs, only_arrived=False):
    eps = []
    for d in dirs:
        good = None
        if (
            only_arrived and (Path(d) / "results.jsonl").exists()
        ):  # learn only from walks that reached the marker
            rows = [
                json.loads(x)
                for x in (Path(d) / "results.jsonl").read_text().splitlines()
                if x.strip()
            ]
            good = {f"{r['seed']}-{r['take']}" for r in rows if r.get("arrived")}
        for p in sorted(Path(d).glob("*.npz")):
            if good is not None and p.stem not in good:
                continue
            z = np.load(p, allow_pickle=False)
            if len(z["acts"]) >= CLIP:
                eps.append((z["pics"], z["acts"]))
    return eps


def cmd_train(a):
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    rnd = random.Random(a.seed)
    eps = load(a.lessons.split(","), a.only_arrived)
    net = Walker()
    if a.init:
        net.load_state_dict(torch.load(a.init, weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    t0 = time.time()
    for ep in range(a.epochs):
        clips = [
            (i, s)
            for i, e in enumerate(eps)
            for s in range(rnd.randrange(CLIP), len(e[0]) - CLIP + 1, CLIP)
        ]
        rnd.shuffle(clips)
        tot = hits = n = 0.0
        net.train()
        for b in range(0, len(clips), 8):
            batch = clips[b : b + 8]
            x = torch.stack([to_input(eps[i][0][s : s + CLIP]) for i, s in batch])
            acts = np.stack([eps[i][1][s : s + CLIP] for i, s in batch])
            tc = torch.as_tensor(turn_class(acts[..., 0]))
            kc = torch.as_tensor(acts[..., 1:]).float()
            ot, ok = net(x)
            loss = F.cross_entropy(
                ot.flatten(0, 1), tc.flatten()
            ) + F.binary_cross_entropy_with_logits(ok, kc)
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += float(loss.detach()) * len(batch)
            hits += float((ot.argmax(-1) == tc).float().mean()) * len(batch)
            n += len(batch)
        print(
            json.dumps(
                {
                    "epoch": ep + 1,
                    "loss": round(tot / n, 4),
                    "turn_acc": round(hits / n, 3),
                }
            ),
            flush=True,
        )
        out = Path(
            a.out
        )  # save after every round: a machine restart loses at most one round
        out.mkdir(parents=True, exist_ok=True)
        torch.save(net.state_dict(), out / "checkpoint.pt")
        (out / "checkpoint.json").write_text(
            json.dumps({"epoch": ep + 1, "of": a.epochs})
        )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(net.state_dict(), out / "model.pt")
    info = {"lessons": len(eps), "pictures": int(sum(len(e[0]) for e in eps)), "epochs": a.epochs,
            "seconds": round(time.time() - t0), "params": sum(p.numel() for p in net.parameters())}  # fmt: skip
    (out / "train.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["train"])
    ap.add_argument("--lessons", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--init")
    ap.add_argument(
        "--only-arrived",
        action="store_true",
        help="skip lessons whose walk did not reach the marker",
    )
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args()
    cmd_train(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
