"""Where in the picture is a chest? A small network, 16 columns, trained on pictures that label themselves (README.md has the rule).

    python devtools/chest_eyes/chest_net.py train --data <looks> --train 63001-63030 --choose 63031-63036 --out <folder>
    python devtools/chest_eyes/chest_net.py test --weights <folder>/chest_net.pt --data <scored looks> --worlds 64001-64010 --out result.json

A label says "about here", with its own error, and a chest can be hidden by a hill. So a picture with a chest only asks: somewhere in that stretch there is one,
and nowhere else. The limit comes from the choosing worlds and is stored with the weights. The test runs once.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from looks import across  # noqa: E402

COLS, W, H = 16, 640, 360
TOP, LOW = 64, 320  # rows used: sky above, the hand and the bar below
FALSE_ALARMS = 0.03  # aimed at on the choosing worlds; the rule allows 0.05
NEAR_M, FAR_M = 6.0, 30.0
SEEN = (
    0.03,
    0.88,
)  # the middle of the chest must be in the picture, above the bar at the bottom; where the game tells the height


class ChestNet(nn.Module):
    def __init__(self, pretrained: bool = False, scale: float = 1.0):
        super().__init__()
        self.scale = scale  # a chest 25 metres away is 10 pixels wide: enlarged, the network sees more of it
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

        w = MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        f = mobilenet_v3_small(weights=w).features
        self.fine, self.deep = f[:4], f[4:9]  # a chest far away is 8 pixels wide
        self.a, self.b = nn.Conv2d(24, 48, 1), nn.Conv2d(48, 48, 1)
        self.head = nn.Sequential(nn.BatchNorm2d(48), nn.Hardswish(), nn.Conv2d(48, 48, 3, padding=1), nn.BatchNorm2d(48), nn.Hardswish(),
                                  nn.Dropout2d(0.1), nn.Conv2d(48, 1, 1))  # fmt: skip
        nn.init.constant_(self.head[-1].bias, -3.0)
        self.register_buffer("mean", torch.tensor((0.485, 0.456, 0.406)).view(1, 3, 1, 1))  # fmt: skip
        self.register_buffer("std", torch.tensor((0.229, 0.224, 0.225)).view(1, 3, 1, 1))  # fmt: skip

    def forward(self, x):
        """uint8 RGB (N, 3, 256, 640) -> how much a chest is in each column (N, 16), before the sigmoid. A narrower piece has fewer columns."""
        cols, x = x.shape[3] * COLS // W, x.float()
        if self.scale != 1:
            x = nn.functional.interpolate(x, scale_factor=self.scale, mode="bilinear", align_corners=False)  # fmt: skip
        c = self.fine((x / 255 - self.mean) / self.std)
        d = self.deep(c)
        up = nn.functional.interpolate(self.b(d), c.shape[2:], mode="bilinear", align_corners=False)  # fmt: skip
        return nn.functional.adaptive_max_pool2d(self.head(self.a(c) + up), (1, cols))[:, 0, 0]  # fmt: skip


def folders(data, worlds: str) -> list:
    out = []
    for part in worlds.split(","):
        lo, hi = map(int, (part + "-" + part).split("-")[:2])
        out += [Path(data) / str(k) for k in range(lo, hi + 1)]
    missing = [f.name for f in out if not (f / "done.json").exists()]
    if missing:
        raise SystemExit(f"not recorded completely: {missing}")
    return out


def picture(file, top=TOP):
    im = cv2.imread(str(file))
    if im is None:
        raise SystemExit(f"cannot read {file}")
    return im[top:LOW, :, ::-1].transpose(2, 0, 1)


def learned(data, worlds: str):
    """Pictures and, for each column: may a chest be here (1), surely not (0)."""
    x, may, there = [], [], []
    for f in folders(data, worlds):
        for line in (f / "looks.jsonl").read_text().splitlines():
            r = json.loads(line)
            m = np.zeros(COLS, np.float32)
            if r["label"] == "chest":
                lo, hi = (r["x"] - r["err"]) * COLS, (r["x"] + r["err"]) * COLS
                m[max(0, int(np.floor(lo))) : min(COLS, int(np.floor(hi)) + 1)] = 1
            x.append(picture(f / r["file"]))
            may.append(m)
            there.append(r["label"] == "chest")
    return torch.from_numpy(np.array(x)), torch.from_numpy(np.array(may)), torch.tensor(there)  # fmt: skip


def loss_of(s, may, there):
    log0 = nn.functional.logsigmoid(-s)  # nothing here
    none = -(log0 * (1 - may)).sum(1) / (1 - may).sum(1).clamp(min=1)
    best = torch.where(may > 0, s, torch.full_like(s, -1e4)).max(1).values
    some = -nn.functional.logsigmoid(best)
    top = -(log0 * (1 - may)).min(1).values  # the worst false one counts most
    return (none + 0.5 * top + torch.where(there, some, torch.zeros_like(some))).mean()


def varied(x, may, g):
    n = len(x)
    x, may = x.float(), may.clone()
    m = torch.rand(n, generator=g) < 0.5
    x[m], may[m] = x[m].flip(3), may[m].flip(1)
    x = x * (0.65 + 0.7 * torch.rand(n, 1, 1, 1, generator=g)) * (0.9 + 0.2 * torch.rand(n, 3, 1, 1, generator=g))  # fmt: skip
    dy = int(torch.randint(-24, 25, (1,), generator=g))
    return torch.roll(x, dy, 2).clamp(0, 255), may


def pieces(x, may, there, cols: int, g):
    """A piece of each picture, ``cols`` columns wide: with the whole stretch where the chest may be, or without a promise that it is there."""
    out, m, t, px = [], [], there.clone(), W // COLS
    for i in range(len(x)):
        k = torch.nonzero(may[i])[:, 0]
        lo, hi = 0, COLS - cols
        if there[i] and int(k[-1] - k[0]) < cols:
            lo, hi = max(0, int(k[-1]) - cols + 1), min(COLS - cols, int(k[0]))
        elif there[i]:
            t[i] = False
        a = int(torch.randint(lo, hi + 1, (1,), generator=g))
        out.append(x[i, :, :, a * px : (a + cols) * px])
        m.append(may[i, a : a + cols])
    return torch.stack(out), torch.stack(m), t


@torch.no_grad()
def judge(m, x) -> np.ndarray:
    m.eval()
    return torch.cat([(torch.sigmoid(m(x[i : i + 16])) + torch.sigmoid(m(x[i : i + 16].flip(3))).flip(1)) / 2 for i in range(0, len(x), 16)]).numpy()  # fmt: skip


def rough(p, may, there) -> dict:
    """On self-labelled pictures: the limit, and how often the best column is where the label says."""
    limit = float(np.quantile(p[~there].max(1), 1 - FALSE_ALARMS))
    q = p[there]
    hit = (q.max(1) > limit) & (may[there][np.arange(len(q)), q.argmax(1)] > 0)
    return {"limit": round(limit, 4), "pointed_right": round(float(hit.mean()), 3), "chest": int(there.sum()), "none": int((~there).sum())}  # fmt: skip


def train(a) -> None:
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    x, may, there = learned(a.data, a.train)
    cx, cm, ct = learned(a.data, a.choose)
    print(json.dumps({"train": len(x), "chest": int(there.sum()), "choose": len(cx)}), flush=True)  # fmt: skip
    m = ChestNet(pretrained=not a.start, scale=a.scale)
    if a.start:
        m.load_state_dict(load(a.start)[0][0].state_dict())
    old = [*m.fine.parameters(), *m.deep.parameters()]
    new = [*m.a.parameters(), *m.b.parameters(), *m.head.parameters()]
    opt = torch.optim.AdamW([{"params": old, "lr": a.lr / 5}, {"params": new, "lr": a.lr}], weight_decay=0.02)  # fmt: skip
    steps = len(x) // a.batch
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [a.lr / 5, a.lr], total_steps=a.epochs * steps)  # fmt: skip
    best, out = (-1.0,), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for e in range(a.epochs):
        m.train()
        t, order, total = time.time(), torch.randperm(len(x), generator=g), 0.0
        for i in range(steps):
            k = order[i * a.batch : (i + 1) * a.batch]
            xx, mm, tt = x[k], may[k], there[k]
            if a.piece < COLS:
                xx, mm, tt = pieces(xx, mm, tt, a.piece, g)
            xx, mm = varied(xx, mm, g)
            loss = loss_of(m(xx), mm, tt)
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            total += loss.item()
        n = rough(judge(m, cx), cm.numpy(), ct.numpy())
        print(json.dumps({"epoch": e, "loss": round(total / steps, 3), **n, "s": round(time.time() - t)}), flush=True)  # fmt: skip
        if (n["pointed_right"],) > best:
            best = (n["pointed_right"],)
            torch.save({"state": m.state_dict(), "scale": m.scale, "limit": n["limit"], "choose": n, "epoch": e}, out / "chest_net.pt")  # fmt: skip


def score(p, rows, limit: float, fov: float) -> dict:
    """``rows``: cam and what the game says is in view (way, metres). Within one column of the true one counts as pointed at."""
    near, hit, none, false = 0, 0, 0, 0
    for q, r in zip(p, rows):
        cols = [(across(s["way"], r["cam"], fov), s["metres"], s.get("down", 0.5)) for s in r["seen"]]  # fmt: skip
        cols = [(min(COLS - 1, int(c * COLS)), d if SEEN[0] <= y <= SEEN[1] else 0) for c, d, y in cols if c is not None]  # fmt: skip
        said = np.flatnonzero(q > limit)
        for c, d in cols:
            if NEAR_M <= d <= FAR_M:
                near += 1
                hit += bool(len(said) and np.abs(said - c).min() <= 1)
        if not cols:
            none += 1
            false += len(said) > 0
    return {"chests": near, "pointed_at": round(hit / max(1, near), 3), "pictures_without": none, "false": round(false / max(1, none), 3)}  # fmt: skip


def load(weights):
    """One network or several joined, and the limit."""
    d = torch.load(weights, map_location="cpu", weights_only=True)
    out = []
    for one in d.get("joined") or [d]:
        m = ChestNet(scale=one.get("scale", 1.0))
        m.load_state_dict(one["state"])
        out.append(m)
    return out, d["limit"]


def top_of(weights) -> int:
    """The first row of the picture this network is given; the first ones never saw the top 64."""
    return int(torch.load(weights, map_location="cpu", weights_only=True).get("top", TOP))  # fmt: skip


def together(models, x) -> np.ndarray:
    return np.mean([judge(m, x) for m in models], 0)


def join(a) -> None:
    """Average the networks; the limit from all choosing worlds; and how it does on worlds that did not help to set it."""
    models = [load(w)[0][0] for w in a.weights]
    P, M, T, F = [], [], [], []
    for f in folders(a.data, a.choose):
        x, may, there = learned(f.parent, f.name)
        P.append(together(models, x))
        M.append(may.numpy())
        T.append(there.numpy())
        F += [f.name] * len(x)
    p, may, there, w = np.concatenate(P), np.concatenate(M), np.concatenate(T), np.array(F)  # fmt: skip
    n = rough(p, may, there)
    left = []  # each world judged with the limit of the others
    for k in np.unique(w):
        limit, me = rough(p[w != k], may[w != k], there[w != k])["limit"], w == k
        left.append(float((p[me & ~there].max(1) > limit).mean()))
    print(json.dumps({"networks": len(models), **n, "false_on_a_new_world": {"mean": round(float(np.mean(left)), 3), "worst": round(max(left), 3)}}))  # fmt: skip
    torch.save({"joined": [{"state": m.state_dict(), "scale": m.scale} for m in models], "limit": n["limit"], "choose": n}, a.out)  # fmt: skip


def test(a) -> None:
    from luanti_chests import FOV

    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    (models, limit), top = load(a.weights), top_of(a.weights)
    by, P, R = {}, [], []
    for f in folders(a.data, a.worlds):
        rows = [json.loads(q) for q in (f / "truth.jsonl").read_text().splitlines()]
        p = together(
            models,
            torch.from_numpy(np.array([picture(f / r["file"], top) for r in rows])),
        )
        by[f.name] = score(p, rows, limit, FOV)
        P.append(p)
        R += rows
    n = score(np.concatenate(P), R, limit, FOV)
    ok = {"pointed_at >= 0.70": n["pointed_at"] >= 0.70, "false <= 0.05": n["false"] <= 0.05}  # fmt: skip
    counts = n["chests"] >= 100 and n["pictures_without"] >= 100
    r = {"all": n, "limit": limit, "top": top, "rules": ok, "counts": counts, "PASS": all(ok.values()) and counts, "worlds": by,
         "weights_sha256": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest()}  # fmt: skip
    out.write_text(json.dumps(r, indent=1))
    print(json.dumps({k: r[k] for k in ("all", "rules", "counts", "PASS")}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("train")
    for k in ("--data", "--train", "--choose", "--out"):
        t.add_argument(k, required=True)
    t.add_argument("--epochs", type=int, default=12)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr", type=float, default=2e-3)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--scale", type=float, default=1.0)
    t.add_argument(
        "--piece", type=int, default=COLS, help="columns per training picture"
    )
    t.add_argument("--start", help="go on from these weights")
    j = sub.add_parser("join")
    j.add_argument("--weights", nargs="+", required=True)
    for k in ("--data", "--choose", "--out"):
        j.add_argument(k, required=True)
    s = sub.add_parser("test")
    for k in ("--weights", "--data", "--worlds", "--out"):
        s.add_argument(k, required=True)
    a = ap.parse_args()
    {"train": train, "join": join, "test": test}[a.what](a)


if __name__ == "__main__":
    main()
