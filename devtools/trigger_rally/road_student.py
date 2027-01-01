"""A small neural driver for any Trigger Rally road.

It learns in two steps: first it copies the rule-based teacher, also on its own mistakes
(DAgger), then it practises alone and keeps only what drives better.

    python -m devtools.trigger_rally.road_student copy TEACHER.json OUT.npz
    python -m devtools.trigger_rally.road_student practise IN.npz OUT.npz GENERATIONS
    python -m devtools.trigger_rally.road_student test MODEL.npz check
"""

import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .road_drive import drive, line
from .road_practice import keys, road
from .road_teacher import teacher

AHEAD = np.array([2, 4, 7, 11, 16, 22, 30, 40, 52])  # route points, 2 m apart
SIZES = (3 + 3 * len(AHEAD), 40, 40, 3)


def see(rd, i, s):
    """What the driver knows: own speed, turning, sliding, and the road ahead of the car."""
    v = math.hypot(s[5], s[6])
    dx, dy = s[3:5]
    slip = math.atan2(dx * s[6] - dy * s[5], dx * s[5] + dy * s[6]) if v > 3 else 0.0
    at = np.minimum(i + AHEAD, len(rd.route) - 1)
    off = rd.route[at] - s[:2]
    side = np.arctan2(dx * off[:, 1] - dy * off[:, 0], off @ np.array([dx, dy]))
    return np.r_[v / 25.0, s[7], 2.0 * slip, side, 15.0 * rd.bend[at], 3.0 * rd.slope[at]]


def unpack(flat):
    out, k = [], 0
    for a, b in zip(SIZES, SIZES[1:]):
        out.append((flat[k : k + a * b].reshape(a, b), flat[k + a * b : k + a * b + b]))
        k += a * b + b
    return out


def think(layers, x):
    for w, b in layers[:-1]:
        x = np.tanh(x @ w + b)
    w, b = layers[-1]
    x = x @ w + b
    return max(-1.0, min(1.0, x[0])), max(0.0, min(1.0, x[1])), max(0.0, min(1.0, x[2]))


def _lesson(job):
    """One lap. The teacher writes down the right move at every moment, whoever drives."""
    flat, params, car, key, share, seed = job
    teach = teacher(tuple(params))
    layers = unpack(flat) if flat is not None else None
    rng = np.random.default_rng(seed)
    rows = []
    own = [False]

    def policy(rd, i, s):
        right = teach(rd, i, s)
        x = see(rd, i, s)
        rows.append(np.r_[x, right])
        if len(rows) % 15 == 1:
            own[0] = layers is not None and rng.random() < share
        act = think(layers, x) if own[0] else right
        if (len(rows) // 8) % 9 == 5:  # short pushes, so it also learns to recover
            act = (max(-1, min(1, act[0] + push[len(rows) // 72])), act[1], act[2])
        return act

    push = rng.uniform(-0.35, 0.35, 400)
    lap = drive(road(key), policy, car=car)
    return np.array(rows, np.float32), lap


def _own(job):
    flat, car, key = job
    layers = unpack(flat)
    return drive(road(key), lambda rd, i, s: think(layers, see(rd, i, s)), car=car)


def fit(data, flat, epochs, seed=0):
    import torch

    torch.set_num_threads(4)
    torch.manual_seed(seed)
    net = []
    for a, b in zip(SIZES, SIZES[1:]):
        net += [torch.nn.Linear(a, b), torch.nn.Tanh()]
    net = torch.nn.Sequential(*net[:-1])
    if flat is not None:
        for layer, (w, b) in zip(net[::2], unpack(flat)):
            layer.weight.data = torch.tensor(w.T, dtype=torch.float32).contiguous()
            layer.bias.data = torch.tensor(b, dtype=torch.float32)
    x = torch.from_numpy(data[:, :-3].copy())
    y = torch.from_numpy(data[:, -3:].copy())
    # every road also counts mirrored: left and right swap, the pedals stay
    flip = torch.ones(x.shape[1])
    flip[1 : 3 + 2 * len(AHEAD)] = -1
    x, y = torch.cat([x, x * flip]), torch.cat([y, y * torch.tensor([-1.0, 1, 1])])
    steps = epochs * (len(x) // 1024)
    opt = torch.optim.Adam(net.parameters(), 2e-3)
    plan = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    weight = torch.tensor([3.0, 1.0, 1.0])
    for _ in range(steps):
        pick = torch.randint(len(x), (1024,))
        loss = (weight * (net(x[pick]) - y[pick]) ** 2).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        plan.step()
    flat = np.concatenate(
        [v.detach().numpy().ravel() for part in net[::2] for v in (part.weight.T, part.bias)]
    )
    return flat.astype(float), float(loss)


def copy(pool, teach, out, rounds=6):
    begin = time.time()
    flat, data = None, []
    names = keys("practice")
    for r in range(rounds):
        share = 0.0 if r == 0 else min(0.9, 0.35 + 0.15 * r)
        jobs = [
            (flat, teach["params"], teach["car"], k, share, 1000 * r + n)
            for n, k in enumerate(names)
        ]
        got = list(pool.map(_lesson, jobs, chunksize=2))
        data += [rows for rows, _ in got if len(rows)]
        flat, loss = fit(np.concatenate(data), flat, 12 if r < rounds - 1 else 30)
        laps = list(pool.map(_own, [(flat, teach["car"], k) for k in keys("check")]))
        print(r, sum(map(len, data)), round(loss, 4), "check:", line(laps), f"{time.time() - begin:.0f} s", flush=True)
        np.savez(out, flat=flat, car=teach["car"])


def practise(pool, model, out, generations, size=40, per=24, step=0.02, rate=0.015, seed=5):
    """Evolution strategies: many small random changes, then a step towards the better ones."""
    begin = time.time()
    flat, car = model["flat"].astype(float), str(model["car"])
    rng = np.random.default_rng(seed)
    names = keys("practice", 480)
    scale = np.concatenate(
        [np.full(w.size + b.size, max(0.1, w.std())) for w, b in unpack(flat)]
    )
    m = v = np.zeros_like(flat)
    best = (-9.0, flat)
    for g in range(generations):
        if g % 8 == 0:
            laps = list(pool.map(_own, [(flat, car, k) for k in keys("check")]))
            now = float(np.mean([r["score"] for r in laps]))
            if now > best[0]:
                best = (now, flat.copy())
                np.savez(out, flat=flat, car=car)
            print(g, round(now, 3), "check:", line(laps), f"{time.time() - begin:.0f} s", flush=True)
        batch = list(rng.permutation(names)[:per])
        noise = rng.normal(size=(size // 2, len(flat)))
        tries = [flat + sign * step * scale * n for n in noise for sign in (1, -1)]
        laps = pool.map(_own, [(t, car, k) for t in tries for k in batch], chunksize=8)
        score = np.array([r["score"] for r in laps]).reshape(size, per)
        # compare each pair road by road, so an easy road cannot drown out a hard one
        gain = np.clip(score[::2] - score[1::2], -0.5, 0.5).mean(1)
        gain /= gain.std() + 1e-6
        grad = (gain[:, None] * noise).mean(0)
        m = 0.9 * m + 0.1 * grad
        v = 0.99 * v + 0.01 * grad**2
        flat = flat + rate * scale * (m / (1 - 0.9 ** (g + 1))) / (
            np.sqrt(v / (1 - 0.99 ** (g + 1))) + 1e-6
        )
    return best


if __name__ == "__main__":
    task = sys.argv[1]
    with ProcessPoolExecutor() as pool:
        if task == "copy":
            copy(pool, json.loads(open(sys.argv[2]).read()), sys.argv[3])
        elif task == "practise":
            with np.load(sys.argv[2], allow_pickle=False) as model:
                practise(pool, dict(model), sys.argv[3], int(sys.argv[4]))
        elif task == "test" and sys.argv[3] in ("check", "practice"):
            with np.load(sys.argv[2], allow_pickle=False) as model:
                jobs = [(model["flat"], str(model["car"]), k) for k in keys(sys.argv[3])]
            laps = list(pool.map(_own, jobs))
            print(line(laps))
            for r in laps:
                print(r["road"], r["passed"], r["reset"], r["done"], r["adjusted_s"], r["limit_s"])
