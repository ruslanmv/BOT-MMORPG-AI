"""The shooter's eyes: one game picture in; who is where (friend or enemy), and how far the world is (dev only).

MobileNetV3-Small (ImageNet start) with a small feature pyramid. Input 448 x 256.
  people: 56 x 32 squares, each: nobody / friend / enemy, plus where the chest is (dx, dy) and how tall the person looks
  world:  28 x 16 squares, each: sky / wall / ground, and the distance in blocks

    python devtools/luanti_shooter/eyes.py train --data .dev-data/luanti-shooter/train --check .dev-data/luanti-shooter/check \
        --out .dev-data/luanti-shooter/eyes-v1 --epochs 14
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

W, H, PC, PR, WC, WR = 448, 256, 56, 32, 28, 16
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
FAR = 60.0
FRIEND, ENEMY = 1, 2


class Eyes(nn.Module):
    def __init__(self, pretrained=False, ch=64):
        super().__init__()
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

        f = mobilenet_v3_small(
            weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        ).features
        self.s4, self.s8, self.s16, self.s32 = f[:2], f[2:4], f[4:9], f[9:12]
        self.l4 = nn.Sequential(
            nn.Conv2d(16, 32, 3, 2, 1, bias=False),
            nn.BatchNorm2d(32),
            nn.Hardswish(),
            nn.Conv2d(32, ch, 1),
        )
        # the colour of a sleeve is a few pixels: a short road straight from the picture to the squares
        self.raw = nn.Sequential(nn.Conv2d(3, 16, 4, 4, bias=False), nn.BatchNorm2d(16), nn.Hardswish(),
                                 nn.Conv2d(16, 32, 3, 2, 1, bias=False), nn.BatchNorm2d(32), nn.Hardswish(), nn.Conv2d(32, ch, 1))  # fmt: skip
        self.l8, self.l16, self.l32 = (
            nn.Conv2d(24, ch, 1),
            nn.Conv2d(48, ch, 1),
            nn.Conv2d(96, ch, 1),
        )

        def mix(n):
            return nn.Sequential(nn.Conv2d(n, n, 3, 1, 1, groups=n, bias=False), nn.BatchNorm2d(n), nn.Hardswish(),
                                 nn.Conv2d(n, n, 1, bias=False), nn.BatchNorm2d(n), nn.Hardswish())  # fmt: skip

        self.m16, self.m8a, self.m8b = mix(ch), mix(ch), mix(ch)
        self.people, self.world = nn.Conv2d(ch, 3 + 3, 1), nn.Conv2d(ch, 3 + 1, 1)
        with torch.no_grad():  # start with "nobody here" almost everywhere
            self.people.bias[:] = 0
            self.people.bias[0] = 4.5
            self.people.bias[5] = -1.8
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

    def forward(self, x):
        """x: (N, 3, 256, 448), 0..255 -> people (N, 6, 32, 56), world (N, 4, 16, 28)"""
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
            + self.raw(x)
            + F.interpolate(
                p16, size=c8.shape[-2:], mode="bilinear", align_corners=False
            )
        )
        return self.people(self.m8b(self.m8a(p8))), self.world(p16)


BW, BH = 32, 40


def dice(n, g):
    """r(low, high, channels): one random number per picture."""
    return lambda lo, hi, *s: lo + (hi - lo) * torch.rand(n, *s, 1, 1, generator=g)


class Badge(nn.Module):
    """A closer look at one person, cut out of the full picture: 0 = friend (blue sleeves), 1 = enemy (red sleeves)."""

    def __init__(self):
        super().__init__()

        def c(i, o, s=1):
            return nn.Sequential(
                nn.Conv2d(i, o, 3, s, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU()
            )

        self.net = nn.Sequential(
            c(3, 24),
            c(24, 32, 2),
            c(32, 48),
            c(48, 64, 2),
            c(64, 64),
            nn.Conv2d(64, 64, (1, 1)),
            nn.ReLU(),
        )
        self.out = nn.Sequential(
            nn.Linear(128, 32), nn.ReLU(), nn.Dropout(0.2), nn.Linear(32, 1)
        )

    def forward(self, x):
        f = self.net((x.float() - 110.0) / 60.0)
        return self.out(torch.cat([f.amax((2, 3)), f.mean((2, 3))], 1))[:, 0]


def cut(rgb, x, y, h):
    """The person's upper body and arms from the full picture (x, y: chest; h: height of the person; all in -1..1 units)."""
    import cv2

    H0, W0 = rgb.shape[:2]
    ph = h * H0 / 2  # pixels
    cx, cy = (x + 1) / 2 * W0, (1 - y) / 2 * H0
    hh, hw = 0.42 * ph, 0.34 * ph
    m = np.array(
        [
            [BW / (2 * hw), 0, BW / 2 - cx * BW / (2 * hw)],
            [0, BH / (2 * hh), BH / 2 - cy * BH / (2 * hh)],
        ],
        np.float32,
    )
    if ph > 110:  # near people: average the pixels, not just pick some
        k = ph / 110
        rgb = cv2.resize(rgb, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA)
        m[:, :2] *= k
    return cv2.warpAffine(
        rgb, m, (BW, BH), flags=cv2.INTER_LINEAR, borderValue=(110, 110, 110)
    )


def train_badge(a):
    import cv2

    torch.manual_seed(a.seed)
    torch.set_num_threads(a.threads)
    rnd = np.random.default_rng(a.seed)

    def crops(folders, copies):
        X, Y, Dd = [], [], []
        for folder in folders:
            for f in sorted(Path(folder).glob("*.jsonl")):
                for line in f.read_text().splitlines():
                    r = json.loads(line)
                    good = [
                        q
                        for q in r["people"]
                        if q[4] >= 0.4
                        and abs(q[7]) < 0.97
                        and not hidden_by_hud(q[7], q[8])
                    ]
                    if not good:
                        continue
                    im = cv2.imread(str(Path(folder) / "img" / r["img"]))[..., ::-1]
                    for q in good:
                        h = (q[3] - q[1]) / 1.02
                        for k in range(copies):
                            j = (
                                0.05 if k or copies > 1 else 0.03
                            )  # the first network is never exactly right
                            X.append(
                                cut(
                                    im,
                                    q[7] + rnd.normal(0, j) * h * 9 / 16,
                                    q[8] + rnd.normal(0, j) * h,
                                    h * math.exp(rnd.normal(0, 2 * j)),
                                )
                            )
                            Y.append(float(q[6] == ENEMY))
                            Dd.append(q[5])
        return (
            torch.from_numpy(np.stack(X)).permute(0, 3, 1, 2),
            torch.tensor(Y),
            np.array(Dd),
        )

    X, Y, _ = crops(a.data, 4)
    Xc, Yc, Dc = crops(a.check, 1)
    m, g = Badge(), torch.Generator().manual_seed(a.seed)
    opt = torch.optim.AdamW(m.parameters(), lr=3e-3, weight_decay=0.02)
    n, bs = len(X), 128
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, 3e-3, total_steps=a.epochs * math.ceil(n / bs)
    )
    best, out = -1, Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"cut_outs": n, "check": len(Xc)}), flush=True)
    for ep in range(1, a.epochs + 1):
        m.train()
        order = torch.randperm(n, generator=g)
        for i in range(0, n, bs):
            j = order[i : i + bs]
            x = X[j].float()
            r = dice(len(x), g)
            f = torch.rand(len(x), generator=g) < 0.5
            x[f] = x[f].flip(-1)
            x = x * r(0.55, 1.35, 1) * r(0.9, 1.1, 3) + torch.randn(
                x.shape, generator=g
            ) * r(0, 6, 1)
            loss = F.binary_cross_entropy_with_logits(
                m(x.clamp(0, 255)), Y[j] * 0.98 + 0.01
            )
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
        m.eval()
        with torch.no_grad():
            p = torch.sigmoid(m(Xc))
        ok = ((p > 0.5).float() == Yc).numpy()
        res = {"right": round(float(ok.mean()), 4)} | {
            f"right_{lo}_{hi}": round(float(ok[(Dc >= lo) & (Dc < hi)].mean()), 3)
            for lo, hi in ((0, 10), (10, 20), (20, 35))
        }
        if res["right"] >= best:
            best = res["right"]
            torch.save({"state": m.state_dict(), "check": res}, out / "badge.pt")
        print(
            json.dumps({"epoch": ep, "loss": round(loss.item(), 4), **res}), flush=True
        )


def load(weights, device="cpu"):
    d = torch.load(weights, map_location=device, weights_only=True)
    m = Eyes()
    m.load_state_dict(d["state"])
    m.badge = None
    b = Path(weights).with_name("badge.pt")
    if b.exists():  # the closer look lies next to the first network
        m.badge = Badge()
        m.badge.load_state_dict(
            torch.load(b, map_location=device, weights_only=True)["state"]
        )
        m.badge.eval()
    return m.eval().to(device)


def decode(p, least=0.35):
    """People on one picture from the network's squares: list of (x, y, height, team, score), x and y in -1..1 (chest)."""
    prob = torch.softmax(p[:3], 0).numpy()
    off = p[3:].numpy()
    some = prob[1] + prob[2]
    out = []
    left = some.copy()
    while len(out) < 12:
        j, i = np.unravel_index(left.argmax(), left.shape)
        if left[j, i] < least:
            break
        x = ((i + 0.5) / PC * 2 - 1) + off[0, j, i] * 2 / PC
        y = (1 - (j + 0.5) / PR * 2) - off[1, j, i] * 2 / PR
        h = float(np.exp(np.clip(off[2, j, i], -5, 1)))
        hw = max(1, int(round(h * 0.18 * 9 / 16 * PC / 2 + 0.6)))
        up = max(1, int(round(h * PR / 2 * 0.5)))
        a, b = slice(max(0, j - up), j + up + 1), slice(max(0, i - hw), i + hw + 1)
        w = some[a, b]
        enemy = float(
            (prob[2][a, b] * w).sum() / (w * w).sum().clip(1e-6)
        )  # every square of the body votes for the team
        out.append(
            (
                float(x),
                float(y),
                h,
                ENEMY if enemy >= 0.5 else FRIEND,
                float(some[j, i]),
                min(1.0, enemy),
            )
        )
        left[a, b] = 0
    return out


def closer(model, rgb, people):
    """Look closer at everybody found: which team?"""
    if not people or getattr(model, "badge", None) is None:
        return people
    v = torch.sigmoid(
        model.badge(
            torch.from_numpy(
                np.stack([cut(rgb, q[0], q[1], q[2]) for q in people])
            ).permute(0, 3, 1, 2)
        )
    ).tolist()
    return [(*q[:3], ENEMY if e >= 0.5 else FRIEND, q[4], e) for q, e in zip(people, v)]


@torch.no_grad()
def look(model, rgb):
    """One picture (RGB uint8) -> people, world kinds P (3, 16, 28), distance in blocks (16, 28)"""
    import cv2

    small = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA)
    p, w = model(torch.from_numpy(small).permute(2, 0, 1)[None])
    people = closer(model, rgb, decode(p[0]))
    return (
        people,
        torch.softmax(w[0, :3], 0).numpy(),
        torch.exp2(w[0, 3]).clamp(0.2, FAR * 1.5).numpy(),
    )


# -- data ------------------------------------------------------------------------------------------------------------
def hidden_by_hud(x, y):
    """The gun and the bars cover people there (the label only knows about blocks)."""
    return y < -0.80 or (
        x > 0.40 and y < -0.33 - 0.0 * x and x - 0.35 > (y + 0.33) * -0.55
    )


def target(people):
    """Squares (kind, dx, dy, log height, use) for one picture. kind -1: don't care (hardly visible)."""
    k = np.zeros((PR, PC), np.int64)
    o = np.zeros((3, PR, PC), np.float32)
    for q in sorted(people, key=lambda q: -q[5]):  # near people over far ones
        x0, y0, x1, y1, seen, dist, team, cx, cy = q[:9]
        h = (y1 - y0) / 1.02
        lo, hi = (
            (q[9], q[10]) if len(q) > 10 else (0.25, 1.6)
        )  # visible part of the body, blocks above the feet
        ya, yb = (
            y0 + (y1 - y0) * max(0, lo - 0.2) / 1.75,
            y0 + (y1 - y0) * min(1.75, hi + 0.15) / 1.75,
        )
        w = min(x1 - x0, h * 0.24)
        i0, i1 = (cx - w / 2 + 1) / 2 * PC, (cx + w / 2 + 1) / 2 * PC
        j0, j1 = (1 - yb) / 2 * PR, (1 - ya) / 2 * PR
        a0, a1 = int(math.floor(i0 + 0.3)), int(math.ceil(i1 - 0.3))
        b0, b1 = int(math.floor(j0 + 0.3)), int(math.ceil(j1 - 0.3))
        a1, b1 = max(a1, a0 + 1), max(b1, b0 + 1)
        dim = seen < 0.3 or hidden_by_hud(cx, cy) or h < 0.045
        for j in range(max(0, b0), min(PR, b1)):
            for i in range(max(0, a0), min(PC, a1)):
                k[j, i] = -1 if dim else team
                o[0, j, i] = (cx - ((i + 0.5) / PC * 2 - 1)) * PC / 2
                o[1, j, i] = -(cy - (1 - (j + 0.5) / PR * 2)) * PR / 2
                o[2, j, i] = math.log(max(1e-3, h))
    return k, o


def read(folders):
    import cv2

    ims, ks, os_, wk, wd, rows = [], [], [], [], [], []
    for folder in folders:
        for f in sorted(Path(folder).glob("*.jsonl")):
            for line in f.read_text().splitlines():
                r = json.loads(line)
                im = cv2.imread(str(Path(folder) / "img" / r["img"]))
                if im is None:
                    continue
                ims.append(
                    cv2.resize(im[..., ::-1], (W, H), interpolation=cv2.INTER_AREA)
                )
                k, o = target(r["people"])
                ks.append(k)
                os_.append(o)
                wk.append(
                    np.frombuffer(r["kinds"].encode(), np.uint8)
                    .reshape(WR, WC)
                    .astype(np.int64)
                    - 48
                )
                wd.append(np.array(r["dists"], np.float32).reshape(WR, WC))
                rows.append(r)

    def t(v):
        return torch.from_numpy(np.stack(v))

    return t(ims).permute(0, 3, 1, 2), t(ks), t(os_), t(wk), t(wd), rows


def augment(x, k, o, wk, wd, g):
    """Mirror (the gun moves to the other side: fine), light and a little colour. Never so much colour that red turns blue."""
    x = x.float()
    n = len(x)
    flip = torch.rand(n, generator=g) < 0.4
    x[flip], k[flip], wk[flip], wd[flip] = (
        x[flip].flip(-1),
        k[flip].flip(-1),
        wk[flip].flip(-1),
        wd[flip].flip(-1),
    )
    fo = o[flip].flip(-1)
    fo[:, 0] = -fo[:, 0]
    o[flip] = fo
    r = dice(n, g)
    x = x * r(0.6, 1.3, 1) * r(0.92, 1.08, 3)
    m = x.mean((1, 2, 3), keepdim=True)
    x = (x - m) * r(0.75, 1.25, 1) + m
    grey = x.mean(1, keepdim=True)
    x = grey + (x - grey) * r(0.7, 1.3, 1)
    return (
        (x + torch.randn(x.shape, generator=g) * r(0, 5, 1)).clamp(0, 255),
        k,
        o,
        wk,
        wd,
    )


CLASS_W = torch.tensor([1.0, 3.0, 3.0])


def loss_of(p, w, k, o, wk, wd):
    ce = F.cross_entropy(p[:, :3], k, weight=CLASS_W, ignore_index=-1, reduction="none")
    pt = torch.exp(-F.cross_entropy(p[:, :3], k, ignore_index=-1, reduction="none"))
    some = (k > 0).float()
    n = some.sum().clamp(20)
    people = (ce * (1 - pt) ** 1.5).sum() / n
    # which team, given that somebody is there: its own loss, because this is the point of the task
    who = F.cross_entropy(p[:, 1:3], (k - 1).clamp(0), reduction="none")
    team = (who * some).sum() / n
    reg = (
        F.smooth_l1_loss(p[:, 3:], o, reduction="none", beta=0.3).sum(1) * some
    ).sum() / n
    world = F.cross_entropy(w[:, :3], wk)
    t = torch.log2(wd.clamp(0.4, FAR))
    dist = (F.smooth_l1_loss(w[:, 3], t, reduction="none", beta=0.3) * (wk != 0)).mean()
    return people + team + 0.4 * reg + 0.3 * world + 0.3 * dist


@torch.no_grad()
def score(model, X, rows, bs=32):
    """What the player needs: people found, false alarms, right team, aim error."""
    model.eval()
    out = {}
    tot = {"near": [0, 0], "mid": [0, 0], "far": [0, 0]}
    fp = right = matched = shown = wrong_enemy = called_enemy = 0
    err = []
    for i in range(0, len(X), bs):
        p, _ = model(X[i : i + bs])
        for b in range(len(p)):
            got = decode(p[b])
            true = [
                q
                for q in rows[i + b]["people"]
                if abs(q[7]) < 0.98 and abs(q[8]) < 0.98
            ]
            used = set()
            for q in sorted(true, key=lambda q: q[5]):
                clear = (
                    q[4] >= 0.45
                    and not hidden_by_hud(q[7], q[8])
                    and (q[3] - q[1]) > 0.06
                )
                best = None
                for n, d in enumerate(got):
                    if n in used:
                        continue
                    e = math.hypot((d[0] - q[7]) * 16 / 9, d[1] - q[8])
                    if e < max(0.12, 0.45 * (q[3] - q[1])) and (
                        best is None or e < best[0]
                    ):
                        best = (e, n)
                if best:
                    used.add(best[1])
                if clear:
                    band = "near" if q[5] < 10 else "mid" if q[5] < 20 else "far"
                    tot[band][1] += 1
                    if best:
                        tot[band][0] += 1
                        matched += 1
                        t = got[best[1]][3]
                        right += t == q[6]
                        called_enemy += t == ENEMY
                        wrong_enemy += t == ENEMY and q[6] == FRIEND
                        err.append(best[0] / (q[3] - q[1]))
            shown += len(got)
            fp += len(got) - len(used)
    for band, (a, b) in tot.items():
        out[f"found_{band}"] = round(a / max(1, b), 3)
    out |= {"right_team": round(right / max(1, matched), 3), "friend_called_enemy": round(wrong_enemy / max(1, called_enemy), 4),
            "false_alarms_per_picture": round(fp / len(X), 3), "aim_error_share_of_height": round(float(np.median(err)) if err else 1, 3), "people": sum(b for _, b in tot.values())}  # fmt: skip
    return out


def train(a):
    torch.manual_seed(a.seed)
    torch.set_num_threads(a.threads)
    g = torch.Generator().manual_seed(a.seed)
    X, K, Off, WK, WD, _ = read(a.data)
    Xc, _, _, _, _, Rc = read(a.check)
    print(json.dumps({"train": len(X), "check": len(Xc)}), flush=True)
    model = load(a.init) if a.init else Eyes(pretrained=True)
    model.badge = None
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
            if len(j) >= 4:
                x, *rest = augment(
                    X[j].clone(),
                    K[j].clone(),
                    Off[j].clone(),
                    WK[j].clone(),
                    WD[j].clone(),
                    g,
                )
                loss = loss_of(*model(x), *rest)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                opt.step()
                tot += loss.item() * len(j)
            sched.step()
        m = score(model, Xc, Rc)
        key = (
            m["found_near"]
            + m["found_mid"]
            + 0.5 * m["found_far"]
            + 2 * m["right_team"]
            - 0.5 * min(1, m["false_alarms_per_picture"])
        )
        if key > best:
            best = key
            torch.save(
                {"state": model.state_dict(), "epoch": ep, "check": m, "input": [W, H]},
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
    (out / "train.json").write_text(
        json.dumps(
            {
                "data": [str(x) for x in a.data],
                "pictures": len(X),
                "epochs": a.epochs,
                "lr": a.lr,
                "init": a.init,
                "best": best,
            },
            indent=1,
        )
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("badge", help="train the closer look (friend or enemy)")
    b.add_argument("--data", nargs="+", required=True)
    b.add_argument("--check", nargs="+", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--epochs", type=int, default=20)
    b.add_argument("--seed", type=int, default=1)
    b.add_argument("--threads", type=int, default=3)
    t = sub.add_parser("train")
    t.add_argument("--data", nargs="+", required=True)
    t.add_argument("--check", nargs="+", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--epochs", type=int, default=14)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr", type=float, default=2e-3)
    t.add_argument("--seed", type=int, default=1)
    t.add_argument("--threads", type=int, default=3)
    t.add_argument("--init")
    c = sub.add_parser("check")
    c.add_argument("--data", nargs="+", required=True)
    c.add_argument("--weights", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "train":
        train(a)
    elif a.cmd == "badge":
        train_badge(a)
    else:
        X, *_, R = read(a.data)
        print(json.dumps({"pictures": len(X), **score(load(a.weights), X, R)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
