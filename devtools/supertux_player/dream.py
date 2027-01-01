"""SuperTux: a network learns how the game moves, and the AI thinks ahead in its own head.

1. watch: players of all kinds run around in practice levels; each moment and the next one are kept.
2. learn: a small network (the "dream") learns from them what happens next: where Tux lands, how fast he is,
   whether he is lost.
3. play: before each move the AI imagines about a hundred short futures in its dream and takes the best. It uses only
   what Tux has seen so far (its own map of the level), never the real game's future and never where the finish is.

    python -m devtools.supertux_player.dream watch OUT.npz MINUTES PLAYER.pt
    python -m devtools.supertux_player.dream learn DATA.npz OUT.pt MINUTES
    python -m devtools.supertux_player.dream test DREAM.pt check
"""

import heapq
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
from torch import nn

from .build import ROOT
from .learn import Player, Try, line
from .levels import levels
from .search import idea
from .world import COLS, MOVES, ROWS

os.environ["TUX_PIT"] = "1"  # the bottom of the level is shown as danger

LEFT, ABOVE = 7, 9  # where Tux is in the picture (agent.cpp)
SOLID, PLATFORM, HURT, WATER, ENEMY, GOOD, BOX, GOAL = 1, 2, 4, 8, 16, 32, 64, 128
STILL = SOLID | PLATFORM | HURT | WATER | BOX
PH, PW = np.mgrid[-4:4, -3:4].reshape(2, -1)  # the blocks around Tux that decide what happens next
NEAR, AHEAD, HIGH, WIDE = 3, 26, 400, 3000
BITS = np.array([SOLID, PLATFORM, HURT, WATER, BOX], np.uint8)
NUMS = 9 + 2 * len(MOVES) + 5 * NEAR
CARE = 8  # being lost is rare, so it counts this much more while learning
SPEED = np.array([320.0, 600.0], np.float32)


class Dream(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(len(BITS) * len(PH) + NUMS, 384), nn.ReLU(), nn.Linear(384, 256), nn.ReLU(),
            nn.Linear(256, 256), nn.ReLU(), nn.Linear(256, 7),
        )  # fmt: skip

    def forward(self, cells, nums):
        """Step sideways and down (blocks), new speed; then on the ground? lost? big?"""
        bits = ((cells[:, :, None] & torch.from_numpy(BITS)) > 0).flatten(1).float()
        return self.net(torch.cat([bits, nums], 1))


def foes_of(seen, x, y):
    """Enemies in the picture as points: where, how fast, spiky? (one point for each block they cover)."""
    r, c = np.nonzero(seen[0] & ENEMY)
    col, row = int(np.floor(x / 32)) - LEFT, int(np.floor((y - 16) / 32)) - ABOVE
    v = seen[1:, r, c].astype(np.int8).astype(np.float32) / 16 * 4  # pixels each choice
    return np.stack([(c + col) * 32 + 16.0, (r + row) * 32 + 16.0, v[0], v[1], (seen[0, r, c] & HURT) > 0], 1).astype(np.float32)


class Memory:
    """The level as the AI has seen it so far."""

    def __init__(self):
        self.map, self.seen = np.zeros((HIGH, WIDE), np.uint8), np.zeros((HIGH, WIDE), bool)
        self.right = 0

    def add(self, seen, x, y):
        c, r = int(np.floor(x / 32)) - LEFT, int(np.floor((y - 16) / 32)) - ABOVE
        cells = np.where(seen[0] & ENEMY, 0, seen[0] & (STILL | GOAL | GOOD))
        a, b = max(0, -r), max(0, -c)
        e, g = min(ROWS, HIGH - r), min(COLS, WIDE - c)
        if a < e and b < g:
            self.map[r + a : r + e, c + b : c + g] = cells[a:e, b:g]
            self.seen[r + a : r + e, c + b : c + g] = True
            self.right = max(self.right, c + g - 1)

    def around(self, x, y):
        r = np.clip(np.floor((y - 16) / 32).astype(np.int64)[:, None] + PH, 0, HIGH - 1)
        c = np.clip(np.floor(x / 32).astype(np.int64)[:, None] + PW, 0, WIDE - 1)
        return self.map[r, c]


def nums_of(x, y, vx, vy, ground, big, swim, last, move, foes, alive=None):
    """Numbers for many futures at once. foes: (how many, 5) or (futures, how many, 5)."""
    n = len(x)
    out = np.zeros((n, NUMS), np.float32)
    out[:, 0], out[:, 1] = vx / SPEED[0], vy / SPEED[1]
    out[:, 2], out[:, 3], out[:, 4] = ground, big, swim
    out[:, 5], out[:, 6] = x / 32 % 1, y / 32 % 1
    out[:, 7], out[:, 8] = np.abs(vx) > 225, 1
    k = np.arange(n)
    out[k, 9 + last] = 1
    out[k, 9 + len(MOVES) + move] = 1
    part = out[:, 9 + 2 * len(MOVES) :]
    part[:, 0::5] = 4  # nobody near
    if len(foes):
        dx, dy = (foes[:, 0] - x[:, None]) / 32, (foes[:, 1] - (y[:, None] - 16)) / 32
        far = dx * dx + dy * dy
        if alive is not None:
            far = np.where(alive, far, 1e9)
        for i, f in enumerate(np.argsort(far, 1)[:, :NEAR].T):
            ok = far[k, f] < 16
            row = np.stack([dx[k, f], dy[k, f], foes[f, 2] / 8, foes[f, 3] / 8, foes[f, 4]], 1)
            part[ok, 5 * i : 5 * i + 5] = row[ok]
    return out


def watch(job):
    """Mixed players collect moments: the trained one, and random ideas that make many mistakes."""
    state, names, seed, seconds = job
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    rng, net, until = np.random.default_rng(seed), Player().eval(), time.time() + seconds
    net.load_state_dict(state)
    places, rows = {}, []
    t = Try(names, rng, places)
    plan, style = [], 0
    while time.time() < until:
        f, seen = t.f, t.map
        if not plan:
            style = rng.random()
            plan = idea(rng, t.last)[: int(rng.integers(8, 40))]
        if style < 0.4:
            with torch.inference_mode():
                m, n = t.see()
                logits, _ = net(torch.tensor(m)[None], torch.from_numpy(n)[None])
            move = int(torch.distributions.Categorical(logits=logits[0]).sample())
            plan.pop(0)
        else:
            move = plan.pop(0)
        last = t.last
        _, over = t.act(move)
        g = t.f
        if t.end != "broken" and f["state"] == 0:
            one = lambda v: np.array([v], np.float32)  # noqa: E731
            foes = foes_of(seen, f["x"], f["y"])
            nums = nums_of(one(f["x"]), one(f["y"]), one(f["vx"]), one(f["vy"]), f["ground"], f["big"], f["swim"],
                           np.array([last]), np.array([move]), foes)[0]  # fmt: skip
            r = ABOVE + PH
            cells = np.where(seen[0][r, LEFT + PW] & ENEMY, 0, seen[0][r, LEFT + PW] & STILL).astype(np.uint8)
            step = np.array([(g["x"] - f["x"]) / 32, (g["y"] - f["y"]) / 32, g["vx"] / SPEED[0], g["vy"] / SPEED[1],
                             g["ground"], g["state"] < 0, g["big"]], np.float32)  # fmt: skip
            if abs(step[0]) < 2 and abs(step[1]) < 2:
                rows.append((cells, nums, step))
        if over:
            places.setdefault(t.name, []).extend(t.spots[:-2])
            places[t.name] = places[t.name][-12:]
            plan = []
            t.restart()
    t.world.close()
    return [np.stack([r[k] for r in rows]) for k in range(3)]


def learn(file, out, minutes):
    d = np.load(file)
    cells, nums, step = (torch.from_numpy(d[k]) for k in ("cells", "nums", "step"))
    torch.manual_seed(3)
    torch.set_num_threads(4)
    n = len(cells)
    held = n // 20  # the newest moments are never learned from
    net = Dream()
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    begin, k, total = time.time(), 0, 60 * minutes
    lost, care = step[:, 5], torch.tensor([1.0, CARE, 1.0])
    print(n, "moments, lost in", f"{lost.mean():.4f}", flush=True)
    while (now := time.time() - begin) < total:
        opt.param_groups[0]["lr"] = 2e-3 * (1 - now / total) + 2e-5
        p = torch.randint(n - held, (2048,))
        y = net(cells[p], nums[p])
        t = step[p]
        loss = nn.functional.smooth_l1_loss(y[:, :4], t[:, :4], beta=0.02) * 10
        loss = loss + nn.functional.binary_cross_entropy_with_logits(y[:, 4:], t[:, 4:], pos_weight=care)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        k += 1
        if k % 2000 == 0:
            report(net, cells[-held:], nums[-held:], step[-held:], f"{now / 60:.1f} min, {k} steps:")
    torch.save(net.state_dict(), out)
    report(net, cells[-held:], nums[-held:], step[-held:], "end:")


def report(net, cells, nums, step, text):
    with torch.inference_mode():
        y = torch.cat([net(c, n) for c, n in zip(cells.split(8192), nums.split(8192))])
    off = (y[:, :2] - step[:, :2]).abs() * 32
    lost, say = step[:, 5] > 0, y[:, 5] > 0
    early = say & lost
    print(text, f"wrong by {off[:, 0].mean():.2f} and {off[:, 1].mean():.2f} pixels (worst 1 in 100: {off.max(1)[0].quantile(0.99):.1f}),",
          f"ground right {((y[:, 4] > 0) == (step[:, 4] > 0)).float().mean():.3f},",
          f"lost: {early.sum() / max(1, lost.sum()):.2f} seen before, {(say & ~lost).sum() / max(1, say.sum()):.2f} false alarms", flush=True)  # fmt: skip


class Thinker:
    def __init__(self, state, seed=0, futures=96):
        self.net, self.rng, self.many = Dream().eval(), np.random.default_rng(seed), futures
        self.net.load_state_dict(state)
        self.memory, self.plan, self.way, self.turn = Memory(), None, None, 0

    def route(self, x, y):
        """How far each block is from the end of what we know, on the AI's own map (Dijkstra)."""
        m = self.memory
        r, c = int((y - 16) // 32), int(x // 32)
        top, left = max(0, r - 24), max(0, c - 40)
        box = m.map[top : r + 25, left : m.right + 1]
        seen = m.seen[top : r + 25, left : m.right + 1]
        high, wide = box.shape
        cost = np.ones((high, wide), np.float32)
        floor = np.full(wide, 99)
        for k in range(high - 1, -1, -1):  # the air high above any floor is hard to reach
            floor = np.where(box[k] & (SOLID | PLATFORM | BOX), 0, floor + 1)
            cost[k] += np.where(floor > 5, 3, 0)
        cost[(box & HURT) > 0] = 15
        cost[(box & (SOLID | BOX)) > 0] = 1e9
        cost[~seen] = 6
        far = np.full((high, wide), 1e6, np.float32)
        goal = np.argwhere(box & GOAL)
        heap = [(0.0, int(a), int(b)) for a, b in goal] if len(goal) else [(0.0, k, wide - 1) for k in range(high) if cost[k, -1] < 1e8]
        for _, a, b in heap:
            far[a, b] = 0
        while heap:
            d, a, b = heapq.heappop(heap)
            if d > far[a, b]:
                continue
            for p, q, w in ((a, b + 1, 1), (a, b - 1, 1), (a + 1, b, 1.3), (a - 1, b, 1)):
                if 0 <= p < high and 0 <= q < wide and cost[p, q] < 1e8 and d + cost[p, q] * w < far[p, q]:
                    far[p, q] = d + cost[p, q] * w
                    heapq.heappush(heap, (float(far[p, q]), p, q))
        self.way = far, top, left

    def togo(self, x, y):
        far, top, left = self.way
        r, c = (y - 16) / 32 - top - 0.5, x / 32 - left - 0.5
        best = np.full(len(x), 1e6, np.float32)
        a, b = np.floor(r).astype(int), np.floor(c).astype(int)
        for p in (a, a + 1):
            for q in (b, b + 1):
                ok = (p >= 0) & (q >= 0) & (p < far.shape[0]) & (q < far.shape[1])
                v = np.where(ok, far[np.clip(p, 0, far.shape[0] - 1), np.clip(q, 0, far.shape[1] - 1)], 1e6)
                best = np.minimum(best, v + np.abs(p - r) + np.abs(q - c))
        past = c - (far.shape[1] - 1)  # beyond what we have seen
        return np.where(past > 0, -past, np.minimum(best, 2000))

    def ideas(self):
        plans = [[2] * AHEAD, [1] * AHEAD, [0] * AHEAD, [6] * AHEAD]
        for wait in (0, 2, 4, 7):
            for hold in (3, 6, 10):
                plans.append(([2] * wait + [4] * hold + [2] * AHEAD)[:AHEAD])
        if self.plan is not None:
            keep = list(self.plan[1:]) + [int(self.plan[-1])]
            plans.append(keep)
            for _ in range(24):  # small changes of the last good plan
                new, a = list(keep), int(self.rng.integers(AHEAD))
                new[a : a + int(self.rng.integers(1, 10))] = [int(self.rng.integers(len(MOVES)))] * 10
                plans.append(new[:AHEAD])
        while len(plans) < self.many:
            plans.append(idea(self.rng, 2)[:AHEAD])
        return np.array([p[:AHEAD] for p in plans])

    def imagine(self, f, foes, last, plans):
        n = len(plans)
        x, y, vx, vy = (np.full(n, f[k], np.float32) for k in ("x", "y", "vx", "vy"))
        ground, big, swim = (np.full(n, f[k], np.float32) for k in ("ground", "big", "swim"))
        last, safe = np.full(n, last), np.ones(n, np.float32)
        alive, foes = np.ones((n, len(foes)), bool), foes.copy()
        nearest, when = np.full(n, 1e9, np.float32), np.zeros(n)
        start = self.togo(x[:1], y[:1])[0]
        for k in range(plans.shape[1]):
            move = plans[:, k]
            nums = nums_of(x, y, vx, vy, ground, big, swim, last, move, foes, alive)
            s = self.net(torch.from_numpy(self.memory.around(x, y) & STILL), torch.from_numpy(nums)).numpy()
            down = vy > 0
            x, y, vx, vy = x + s[:, 0] * 32, y + s[:, 1] * 32, s[:, 2] * SPEED[0], s[:, 3] * SPEED[1]
            if len(foes):  # jumped on: that enemy is gone in this future
                under = (np.abs(foes[:, 0] - x[:, None]) < 40) & (foes[:, 1] > y[:, None] - 24) & (foes[:, 1] < y[:, None] + 44)
                alive &= ~(under & (down & (vy < -100))[:, None])
                foes[:, :2] += foes[:, 2:4]
            ground, last = (s[:, 4] > 0).astype(np.float32), move
            big = np.where(s[:, 6] > 0, big, 0)
            risk = 1 / (1 + np.exp(-s[:, 5] + math.log(CARE)))
            safe *= 1 - np.where(risk > 0.03, risk, 0)
            far = self.togo(x, y)
            better = (far < nearest - 0.05) & (safe > 0.6)
            nearest, when = np.where(better, far, nearest), np.where(better, k, when)
        end = np.minimum(self.togo(x, y), 2000)
        # where it ends counts, and a little how near it came; being lost is far worse than being slow
        air = np.where((ground == 0) & (vy > 250), 1.5, 0)
        return safe * (start - 0.7 * end - 0.3 * np.minimum(nearest, 2000) + 20) - 0.02 * when - air - 25 * (1 - safe)

    def move(self, f, seen, last):
        self.memory.add(seen, f["x"], f["y"])
        if self.turn % 4 == 0 or self.way is None:
            self.route(f["x"], f["y"])
        self.turn += 1
        plans = self.ideas()
        with torch.inference_mode():
            points = self.imagine(f, foes_of(seen, f["x"], f["y"]), last, plans)
        self.plan = plans[int(points.argmax())]
        return int(self.plan[0])


def one_game(job):
    state, name, seed, most = job
    torch.set_num_threads(1)
    begin, t, over = time.time(), Try([name], np.random.default_rng(seed)), False
    t.restart(name, seed)
    head = Thinker(state, seed)
    while not over and t.steps < 16 * 240 and time.time() - begin < most:
        _, over = t.act(head.move(t.f, t.map, t.last))
    t.world.close()
    way = 1 - t.best / max(1.0, t.start)
    end = t.end or "time"
    return dict(level=name, end=end, way=1.0 if end == "finish" else round(min(way, 1), 3), seconds=round(t.steps / 16, 1),
                ms=round((time.time() - begin) / max(1, t.steps) * 1000))  # fmt: skip


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "learn":
        learn(sys.argv[2], sys.argv[3], float(sys.argv[4]))
        raise SystemExit
    with ProcessPoolExecutor(4) as pool:
        if what == "watch":
            made = tuple(f"made/{f.stem}" for f in sorted((ROOT / "made/made").glob("*.stl")))
            names = made + levels("practice") * max(1, len(made) // 300)
            state = torch.load(sys.argv[4], weights_only=True)
            got = list(pool.map(watch, [(state, names, 70 + w, 60 * float(sys.argv[3])) for w in range(4)]))
            parts = {k: np.concatenate([g[i] for g in got]) for i, k in enumerate(("cells", "nums", "step"))}
            np.savez(sys.argv[2], **parts)
            print({k: v.shape for k, v in parts.items()})
        elif what == "test" and sys.argv[3] in ("practice", "check"):
            state = torch.load(sys.argv[2], weights_only=True)
            names = levels(sys.argv[3])[:: int((sys.argv + ["1"])[4])]
            games = list(pool.map(one_game, [(state, n, 11, float((sys.argv + ["600"])[5] if len(sys.argv) > 5 else 600)) for n in names]))
            print(line(games))
            for g in games:
                print(json.dumps(g))
