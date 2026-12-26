"""The wood player's eyes: one game picture in, a 32 x 18 map out (what is there, how far) (dev only).

A phone-sized MobileNetV3-Small (ImageNet start) with a small feature pyramid down to 8-pixel cells of a 256 x 144
picture. For every cell: sky / solid / leaves / trunk / water, and the distance in blocks. About 5-15 ms on a CPU.

    python devtools/luanti_wood/eyes.py train --data .dev-data/luanti-wood/train --check .dev-data/luanti-wood/check \
        --out .dev-data/luanti-wood/eyes-v1 --epochs 14
    python devtools/luanti_wood/eyes.py check --data .dev-data/luanti-wood/check --weights .../eyes.pt
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

W, H, COLS, ROWS = 256, 144, 32, 18
KINDS = ["sky", "solid", "leaves", "trunk", "water"]
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
FAR = 60.0


class Eyes(nn.Module):
    def __init__(self, pretrained=False, ch=64):
        super().__init__()
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

        f = mobilenet_v3_small(
            weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        ).features
        self.s4, self.s8, self.s16, self.s32 = (
            f[:2],
            f[2:4],
            f[4:9],
            f[9:12],
        )  # /4, /8, /16, /32
        self.l4 = nn.Sequential(
            nn.Conv2d(16, 32, 3, 2, 1, bias=False),
            nn.BatchNorm2d(32),
            nn.Hardswish(),
            nn.Conv2d(32, ch, 1),
        )
        self.l8, self.l16, self.l32 = (
            nn.Conv2d(24, ch, 1),
            nn.Conv2d(48, ch, 1),
            nn.Conv2d(96, ch, 1),
        )

        def mix(n):
            return nn.Sequential(nn.Conv2d(n, n, 3, 1, 1, groups=n, bias=False), nn.BatchNorm2d(n), nn.Hardswish(),
                                 nn.Conv2d(n, n, 1, bias=False), nn.BatchNorm2d(n), nn.Hardswish())  # fmt: skip

        self.m16, self.m8a, self.m8b = mix(ch), mix(ch), mix(ch)
        self.head = nn.Conv2d(ch, len(KINDS) + 1, 1)
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

    def forward(self, x):
        """x: uint8 or float RGB in 0..255, (N, 3, 144, 256) -> kind scores (N, 5, 18, 32), log2 distance (N, 18, 32)."""
        x = (x.float() / 255.0 - self.mean) / self.std
        c4 = self.s4(x)
        c8 = self.s8(c4)
        c16 = self.s16(c8)
        c32 = self.s32(c16)
        p16 = self.m16(
            self.l16(c16)
            + F.interpolate(
                self.l32(c32), size=c16.shape[-2:], mode="bilinear", align_corners=False
            )
        )
        p8 = (
            self.l8(c8)
            + self.l4(c4)
            + F.interpolate(
                p16, size=c8.shape[-2:], mode="bilinear", align_corners=False
            )
        )
        o = self.head(self.m8b(self.m8a(p8)))
        return o[:, :-1], o[:, -1]


def load(weights, device="cpu"):
    d = torch.load(weights, map_location=device, weights_only=True)
    m = Eyes()
    m.load_state_dict(d["state"])
    return m.eval().to(device)


@torch.no_grad()
def look(model, rgb):
    """One picture (any 16:9 size, RGB uint8) -> P(kind) (5, 18, 32), distance in blocks (18, 32)."""
    import cv2

    small = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA)
    s, d = model(torch.from_numpy(small).permute(2, 0, 1)[None])
    return torch.softmax(s[0], 0).numpy(), torch.exp2(d[0]).clamp(
        0.2, FAR * 1.5
    ).numpy()


# -- data ------------------------------------------------------------------------------------------------------------
def read(folders):
    import cv2

    ims, kinds, dists, worlds = [], [], [], []
    for folder in folders:
        folder = Path(folder)
        for f in sorted(folder.glob("w*.jsonl")):
            for line in f.read_text().splitlines():
                r = json.loads(line)
                im = cv2.imread(str(folder / "img" / r["img"]))
                if im is None:
                    continue
                ims.append(
                    cv2.resize(im[..., ::-1], (W, H), interpolation=cv2.INTER_AREA)
                )
                kinds.append(
                    np.frombuffer(r["kinds"].encode(), np.uint8).reshape(ROWS, COLS)
                    - 48
                )
                dists.append(np.array(r["dists"], np.float32).reshape(ROWS, COLS))
                worlds.append(r["world"])
    return (torch.from_numpy(np.stack(ims)).permute(0, 3, 1, 2), torch.from_numpy(np.stack(kinds)).long(),
            torch.from_numpy(np.stack(dists)), np.array(worlds))  # fmt: skip


def augment(x, k, d, g):
    """Mirror, light and colour changes (other forests, other times of day)."""
    x = x.float()
    n = len(x)
    flip = torch.rand(n, generator=g) < 0.5
    x[flip], k[flip], d[flip] = x[flip].flip(-1), k[flip].flip(-1), d[flip].flip(-1)
    r = lambda lo, hi, *s: lo + (hi - lo) * torch.rand(n, *s, 1, 1, generator=g)
    x = x * r(0.65, 1.3, 1) * r(0.88, 1.12, 3)
    m = x.mean((1, 2, 3), keepdim=True)
    x = (x - m) * r(0.75, 1.25, 1) + m
    grey = x.mean(1, keepdim=True)
    x = grey + (x - grey) * r(0.55, 1.35, 1)
    return (x + torch.randn(x.shape, generator=g) * r(0, 5, 1)).clamp(0, 255), k, d


def loss_of(s, ld, k, d, w):
    ce = F.cross_entropy(s, k, weight=w, label_smoothing=0.02)
    t = torch.log2(d.clamp(0.4, FAR))
    use = (k != 0).float() * (1 + 2 * (k == 3).float())
    return ce + 0.35 * (
        F.smooth_l1_loss(ld, t, reduction="none", beta=0.3) * use
    ).sum() / use.sum().clamp(1)


@torch.no_grad()
def score(model, X, K, D, bs=64):
    model.eval()
    ps, ds = [], []
    for i in range(0, len(X), bs):
        s, d = model(X[i : i + bs])
        ps.append(s.argmax(1))
        ds.append(torch.exp2(d))
    p, d = torch.cat(ps), torch.cat(ds)
    out = {}
    for i, name in enumerate(KINDS):
        tp, fp, fn = (
            ((p == i) & (K == i)).sum().item(),
            ((p == i) & (K != i)).sum().item(),
            ((p != i) & (K == i)).sum().item(),
        )
        out[name] = round(2 * tp / max(1, 2 * tp + fp + fn), 3)
    near = (K == 3) & (D < 16)
    out["near_trunk_recall"] = round(
        ((p == 3) & near).sum().item() / max(1, near.sum().item()), 3
    )
    hit = (K == 3) & (p == 3)
    err = (d[hit] - D[hit]).abs() / D[hit]
    out["trunk_distance_error"] = round(err.median().item(), 3)
    # the question the player asks: which way is the nearest trunk? (pictures with one within 25 blocks)
    good = n = 0
    xs = (torch.arange(COLS) + 0.5) / COLS * 2 - 1
    for a in range(len(X)):
        t = (K[a] == 3) & (D[a] < 25)
        if t.sum() < 2:
            continue
        n += 1
        q = p[a] == 3
        if not q.any():
            continue
        i = (
            torch.where(q, d[a], torch.full_like(d[a], 999)).flatten().argmin().item()
            % COLS
        )
        # right when a true trunk within 1.6x of the nearest one's distance stands in that direction (+- 1.5 cells)
        lim = max(D[a][t].min().item() * 1.6, D[a][t].min().item() + 2)
        cols = torch.where(t & (D[a] <= lim))[1]
        good += bool(((xs[cols] - xs[i]).abs() <= 3.01 / COLS).any())
    out["nearest_trunk_direction"] = round(good / max(1, n), 3)
    out["pictures_with_trunk"] = n
    return out


def train(a):
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    X, K, D, wd = read(a.data)
    Xc, Kc, Dc, _ = read([a.check])
    print(json.dumps({"train": len(X), "worlds": len(set(wd.tolist())), "check": len(Xc),
                      "cells": {n: round((K == i).float().mean().item(), 3) for i, n in enumerate(KINDS)}}), flush=True)  # fmt: skip
    if a.init:
        model = load(a.init)
    else:
        model = Eyes(pretrained=True)
    w = torch.tensor([0.8, 1.0, 1.1, 1.8, 1.1])
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.02)
    steps = a.epochs * math.ceil(len(X) / a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, a.lr, total_steps=steps, pct_start=0.15
    )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    best = -1.0
    for ep in range(1, a.epochs + 1):
        model.train()
        t, tot, order = time.time(), 0.0, torch.randperm(len(X), generator=g)
        for i in range(0, len(X), a.batch):
            j = order[i : i + a.batch]
            if len(j) < 4:
                sched.step()
                continue
            x, k, d = augment(X[j].clone(), K[j].clone(), D[j].clone(), g)
            s, ld = model(x)
            loss = loss_of(s, ld, k, d, w)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            sched.step()
            tot += loss.item() * len(j)
        m = score(model, Xc, Kc, Dc)
        key = m["trunk"] + m["nearest_trunk_direction"]
        if key > best:
            best = key
            torch.save(
                {
                    "state": model.state_dict(),
                    "epoch": ep,
                    "check": m,
                    "input": [W, H],
                    "grid": [COLS, ROWS],
                    "kinds": KINDS,
                },
                out / "eyes.pt",
            )
        print(
            json.dumps(
                {
                    "epoch": ep,
                    "loss": round(tot / len(X), 4),
                    "seconds": round(time.time() - t),
                    "saved": key == best,
                    **m,
                }
            ),
            flush=True,
        )
    (out / "train.json").write_text(json.dumps({"data": [str(x) for x in a.data], "pictures": len(X), "worlds": sorted(set(wd.tolist())),
                                                "epochs": a.epochs, "lr": a.lr, "init": a.init, "best": best}, indent=1))  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", nargs="+", required=True)
    t.add_argument("--check", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--epochs", type=int, default=14)
    t.add_argument("--batch", type=int, default=32)
    t.add_argument("--lr", type=float, default=2.5e-3)
    t.add_argument("--seed", type=int, default=1)
    t.add_argument("--init", help="start from these weights (a later round)")
    c = sub.add_parser("check")
    c.add_argument("--data", nargs="+", required=True)
    c.add_argument("--weights", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "train":
        train(a)
    else:
        X, K, D, _ = read(a.data)
        print(json.dumps({"pictures": len(X), **score(load(a.weights), X, K, D)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
