"""When does she fall? From the movement in the pictures alone: no colours, no shapes, no heights, so it is not tied to one game (rule: README.md; dev only).

    python devtools/falls/falls.py train --data <luanti> --train 67001-67018 --choose 67019-67024 --out falls.pt
    python devtools/falls/falls.py test  --weights falls.pt --data <luanti> --worlds 67101-67112 --out result.json

Thirty small grey pictures a second (at ten a fall is too fast to be followed). Between two of them: how far does each part of the picture move, and which
way; three such steps are put together. Then a small network over about a second, ten answers a second.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

HZ, FAST, SIZE = 10, 3, (160, 90)  # answers a second; pictures for each
ROWS, COLS = ((8, 26), (26, 44), (44, 60), (60, 76)), ((12, 40), (40, 66), (94, 120), (120, 148))  # fmt: skip
# left out: the edges (small map, bars, icons) and the middle, where she stands herself
AHEAD = 3  # pictures after the moment that may be looked at in a video; live it is 0
TILES = len(ROWS) * len(COLS)


def movement(pics, t) -> np.ndarray:
    """(N, 2 * TILES + 1): up and right in picture heights a second for each part, then how much there is to see. The first row is nothing."""
    out = np.zeros((len(pics), 2 * TILES + 1), np.float32)
    for i in range(1, len(pics)):
        f = cv2.calcOpticalFlowFarneback(pics[i - 1], pics[i], None, 0.5, 3, 15, 3, 5, 1.2, 0)  # fmt: skip
        f = f / SIZE[1] / max(float(t[i] - t[i - 1]), 0.02)
        k = 0
        for a, b in ROWS:
            for c, d in COLS:
                part = f[a:b, c:d]
                out[i, k] = -np.median(part[..., 1])
                out[i, k + TILES] = np.median(part[..., 0])
                k += 1
        out[i, -1] = min(float(pics[i].std()) / 50, 2)
    return out.clip(-4, 4)


def tens(x) -> np.ndarray:
    """Thirty a second to ten: the mean of three."""
    x = np.asarray(x, np.float32)
    n = len(x) // FAST
    return x[: n * FAST].reshape(n, FAST, *x.shape[1:]).mean(1)


def truth(t, y) -> np.ndarray:
    """1 = in a fall of 5 metres or more, -1 = does not count (3 to 5 metres), 0 = no fall; for every picture."""
    out, i, n = np.zeros(len(t), int), 1, len(t)
    while i < n:
        if y[i - 1] - y[i] <= 0.12:
            i += 1
            continue
        j = i
        # one still moment in between is the clock of the game server, not ground
        while j + 1 < n and (y[j] - y[j + 1] > 0.12 or j + 2 < n and y[j + 1] - y[j + 2] > 0.12 and y[j] - y[j + 1] > -0.05 and y[j] - y[j - 1] < -0.5):  # fmt: skip
            j += 1
        drop, took = y[i - 1] - y[j], t[j] - t[i - 1]
        fast = max((y[k - 1] - y[min(k + 1, n - 1)]) / max(t[min(k + 1, n - 1)] - t[k - 1], 0.05) for k in range(i, j + 1))  # fmt: skip
        if drop >= 2.95 and drop / max(took, 0.05) >= 4 and fast >= 7:
            out[i : j + 1] = 1 if drop >= 4.95 else -1
        elif drop >= 2.95:
            out[i : j + 1] = -1 if drop / max(took, 0.05) >= 4 else 0
        i = j + 1
    return out


def spans(mark, gap: int = 0) -> list:
    """Runs of True as (first, last); runs with at most ``gap`` pictures between them are one."""
    out: list = []
    for i in np.flatnonzero(mark):
        if out and i - out[-1][1] <= gap + 1:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [tuple(s) for s in out]


class Net(nn.Module):
    """Each answer sees one second back and ``ahead`` pictures forward."""

    def __init__(self, ahead: int = AHEAD, wide: int = 32):
        super().__init__()
        self.ahead = ahead
        self.back = 11 - ahead  # three layers of 5, 5 and 4 see 12 pictures
        self.net = nn.Sequential(
            nn.Conv1d(2 * TILES + 1, wide, 5), nn.GELU(), nn.Dropout(0.2),
            nn.Conv1d(wide, wide, 5), nn.GELU(), nn.Dropout(0.2),
            nn.Conv1d(wide, wide, 4), nn.GELU(), nn.Conv1d(wide, 1, 1))  # fmt: skip

    def forward(self, x):  # (B, N, F) -> (B, N)
        x = nn.functional.pad(x.transpose(1, 2), (self.back, self.ahead))
        return self.net(x)[:, 0]


def read(data, worlds: str) -> list:
    """Every walk: (movement, truth, seconds, world)."""
    out = []
    for part in worlds.split(","):
        lo, hi = map(int, (part + "-" + part).split("-")[:2])
        for w in range(lo, hi + 1):
            with np.load(Path(data) / f"{w}.npz") as d:
                for k in range(len(d.files) // 3):
                    t = d[f"t{k}"]
                    move, slow = movement(d[f"pics{k}"], t), tens(t)
                    out.append((tens(move), truth(slow, tens(d[f"y{k}"])), slow, w))
    return out


def say(m, move) -> np.ndarray:
    m.eval()
    with torch.no_grad():
        return torch.sigmoid(m(torch.from_numpy(move)[None]))[0].numpy()


def finds(p, limit: float, long: int = 2) -> list:
    """At least ``long`` answers in a row over the limit; finds less than a second apart are one."""
    mark = np.zeros(len(p), bool)
    for a, b in spans(np.asarray(p) > limit, 1):
        mark[a : b + 1] = b - a + 1 >= long
    return spans(mark, HZ - 1)


def score(walks, ps, limit: float, long: int = 2) -> dict:
    n = found = false = 0
    late, seconds = [], 0.0
    for (_, y, t, _), p in zip(walks, ps):
        real, some, got = spans(y == 1), spans(y == -1), finds(p, limit, long)
        seconds += float(t[-1])
        n += len(real)
        for a, b in real:
            hit = [s for s in got if s[0] <= b + 3 and s[1] >= a]
            found += bool(hit)
            if hit:
                late.append(
                    float(t[max(min(s[0] for s in hit) + long - 1, a)] - t[a - 1])
                )
        false += sum(not any(s[0] <= b + 3 and s[1] >= a - 1 for a, b in real + some) for s in got)  # fmt: skip
    return {"falls": n, "found": round(found / max(n, 1), 3), "false": false, "minutes": round(seconds / 60, 1), "false_in_5_min": round(false / max(seconds / 300, 1e-6), 2), "noticed_after_s": round(float(np.median(late)), 2) if late else None}  # fmt: skip


def limits(walks, ps, most: float = 0.5) -> tuple:
    """(limit, how long) that find most falls with at most ``most`` false finds in 5 minutes on the choosing worlds (the rule allows 1)."""
    best = (-1.0, 0.99, 2)
    for long in (2, 3, 4, 5, 6):
        for v in np.arange(0.1, 0.99, 0.03):
            r = score(walks, ps, float(v), long)
            if r["false_in_5_min"] <= most and r["found"] > best[0]:
                best = (r["found"], float(v), long)
    return best[1:]


def train(a) -> None:
    torch.manual_seed(a.seed)
    dice = np.random.default_rng(a.seed)
    walks, choose = read(a.data, a.train), read(a.data, a.choose)
    n = max(len(w[1]) for w in walks)
    x, y = np.zeros((len(walks), n, 2 * TILES + 1), np.float32), np.full((len(walks), n), -1.0, np.float32)  # fmt: skip
    for i, (move, mark, _, _) in enumerate(walks):
        x[i, : len(move)], y[i, : len(mark)] = move, mark
    x, y = torch.from_numpy(x), torch.from_numpy(y)
    m = Net(a.ahead)
    opt = torch.optim.AdamW(m.parameters(), lr=3e-3, weight_decay=0.05)
    steps = a.epochs * (len(x) // 16 + 1)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=steps)
    heavy = float((y == 0).sum() / (y == 1).sum()) ** 0.5
    mirror = [r * len(COLS) + c for r in range(len(ROWS)) for c in reversed(range(len(COLS)))]  # fmt: skip
    for e in range(a.epochs):
        m.train()
        total = 0.0
        for k in np.array_split(dice.permutation(len(x)), len(x) // 16 + 1):
            b = x[k].clone()
            if dice.random() < 0.5:
                b[..., :TILES] = b[..., mirror]
                b[..., TILES:-1] = -b[..., [TILES + v for v in mirror]]
            # another game: camera further away, other speed, other gravity
            size = torch.from_numpy(np.exp(dice.uniform(-0.8, 0.8, (len(k), 1, 1))).astype(np.float32))  # fmt: skip
            b[..., :-1] = b[..., :-1] * size + 0.02 * torch.randn_like(b[..., :-1])
            w = (y[k] >= 0) * (1 + (y[k] == 1) * (heavy - 1))
            loss = nn.functional.binary_cross_entropy_with_logits(m(b), y[k].clamp(0), weight=w)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            total += loss.item()
        if e % 10 == 9:
            print(json.dumps({"epoch": e, "loss": round(total / (len(x) // 16 + 1), 4)}), flush=True)  # fmt: skip
    ps = [say(m, w[0]) for w in choose]
    limit, long = limits(choose, ps)
    r = score(choose, ps, limit, long)
    print(json.dumps({"limit": round(limit, 2), "long": long, **r}))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state": m.state_dict(), "ahead": a.ahead, "limit": limit, "long": long, "choose": r}, a.out)  # fmt: skip


class Together(nn.Module):
    """Several trained nets, the mean of what they say."""

    def __init__(self, states, ahead: int):
        super().__init__()
        self.nets = nn.ModuleList(Net(ahead) for _ in states)
        for m, state in zip(self.nets, states):
            m.load_state_dict(state)

    def forward(self, x):
        return torch.logit(torch.stack([torch.sigmoid(m(x)) for m in self.nets]).mean(0).clamp(1e-6, 1 - 1e-6))  # fmt: skip


def load(weights) -> tuple:
    d = torch.load(weights, map_location="cpu", weights_only=True)
    return Together(d["states"] if "states" in d else [d["state"]], d["ahead"]).eval(), d  # fmt: skip


def join(a) -> None:
    """Several nets as one, with a limit of its own from the choosing worlds."""
    parts = [torch.load(w, map_location="cpu", weights_only=True) for w in a.weights]
    states = [d["state"] for d in parts]
    m, walks = Together(states, parts[0]["ahead"]), read(a.data, a.choose)
    ps = [say(m, w[0]) for w in walks]
    limit, long = limits(walks, ps, a.most)
    r = score(walks, ps, limit, long)
    print(json.dumps({"limit": round(limit, 2), "long": long, **r}))
    torch.save({"states": states, "ahead": parts[0]["ahead"], "limit": limit, "long": long, "choose": r, "most": a.most}, a.out)  # fmt: skip


def test(a) -> None:
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    m, d = load(a.weights)
    walks = read(a.data, a.worlds)
    r = score(walks, [say(m, w[0]) for w in walks], d["limit"], d["long"])
    need, most = (0.85, 3) if a.rule == "videos" else (0.90, 1)
    rules = {f"found >= {need}": r["found"] >= need, f"false_in_5_min <= {most}": r["false_in_5_min"] <= most}  # fmt: skip
    r = {"rule": a.rule, **r, "limit": d["limit"], "rules": rules, "PASS": all(rules.values()), "weights_sha256": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest()}  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1))
    print(json.dumps(r, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    t, s, j = (sub.add_parser(name) for name in ("train", "test", "join"))
    j.add_argument("--weights", nargs="+", required=True)
    j.add_argument("--most", type=float, default=0.5, help="false finds in 5 minutes")
    for name in ("--data", "--choose", "--out"):
        j.add_argument(name, required=True)
    for name in ("--data", "--train", "--choose", "--out"):
        t.add_argument(name, required=True)
    t.add_argument("--epochs", type=int, default=60)
    t.add_argument("--ahead", type=int, default=AHEAD)
    t.add_argument("--seed", type=int, default=0)
    for name in ("--weights", "--data", "--worlds", "--out"):
        s.add_argument(name, required=True)
    s.add_argument("--rule", choices=("strict", "videos"), required=True)
    a = ap.parse_args()
    {"train": train, "test": test, "join": join}[a.what](a)


if __name__ == "__main__":
    main()
