"""A small experiment: does built-in physics really help a player that learns from pictures? Made-up worlds, no game.

    python devtools/open_world/physics_test.py --lessons 300 --seed 0 --worlds 9000-9059

Three players learn from the SAME pictures with the same small network and the same number of steps:
  keys     picture + direction of the marker -> which way to go, copied from a teacher that knows the whole map. No physics.
  physics  picture -> how far it is to something closed, in five directions. A fixed rule then walks to the freest way near the marker.
  full     the same eyes as "physics", with body (speed), own map and checker (own_map.py).
Rule and result: docs/autonomous-model-design.md.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random

import numpy as np
import torch
from eyes_practice import Land
from torch import nn

import own_map as om

ROWS, COLS, HORIZON, VIEW = 20, 40, 8, 50.0
SIDES = (-45, -22, 0, 22, 45)
WITHIN = (1.0, 2.0, 3.0, 4.0)
FAR = np.arange(0.25, 14.0, 0.25)
TURNS = 12


class Scene:
    """A world with its own colours, seen from eye height."""

    def __init__(self, land, seed):
        self.land, r = land, np.random.default_rng(seed)
        self.rng = r
        self.boxes = np.array(land.wall + land.hole)
        self.walls = len(land.wall)
        self.ground, self.sky, self.wall = r.uniform(0.35, 0.65), r.uniform(0.6, 0.95), r.uniform(0.1, 0.9)  # fmt: skip
        self.dark = r.uniform(0.12, 0.4)  # how much darker a hole is than the ground
        spots = r.uniform((-45, 0), (45, 110), (60, 2))
        self.shade = np.c_[spots, r.uniform(0.7, 2.5, 60), r.uniform(0.03, 0.2, 60)]  # shadows, harmless  # fmt: skip

    def kinds(self, x, z):
        """0 free, 1 wall, 2 hole."""
        b = self.boxes
        q = (x[..., None] > b[:, 0]) & (x[..., None] < b[:, 1]) & (z[..., None] > b[:, 2]) & (z[..., None] < b[:, 3])  # fmt: skip
        return np.where(q[..., : self.walls].any(-1), 1, np.where(q[..., self.walls :].any(-1), 2, 0))  # fmt: skip

    def along(self, p, yaw, sides, far):
        a = np.radians(yaw - np.asarray(sides, float))[:, None]
        return p[0] - far * np.sin(a), p[1] + far * np.cos(a)

    def metres(self, p, yaw) -> np.ndarray:
        """The true distance to something closed in the five directions, for a body 0.6 m wide."""
        best = np.full(len(SIDES), 99.0)
        for w in (-0.3, 0, 0.3):
            a = math.radians(yaw)
            q = p[0] + w * math.cos(a), p[1] + w * math.sin(a)
            shut = self.kinds(*self.along(q, yaw, SIDES, FAR)) > 0
            best = np.minimum(best, np.where(shut.any(1), FAR[shut.argmax(1)], 99.0))
        return best

    def picture(self, p, yaw) -> np.ndarray:
        cols = np.linspace(-VIEW, VIEW, COLS)
        kind = self.kinds(*self.along(p, yaw, cols, FAR))
        wall = np.where((kind == 1).any(1), FAR[(kind == 1).argmax(1)], 99.0)
        im = np.full((ROWS, COLS), self.sky)
        down = np.arange(ROWS)[:, None] - HORIZON
        im[(down <= 0) & (-down <= 9 / wall[None])] = self.wall
        far = 12.0 / np.maximum(down[HORIZON + 1 :, 0], 1)  # ground distance of a row
        x, z = self.along(p, yaw, cols, far[None])
        at = self.kinds(x, z).T
        s = self.shade
        near = (x[..., None] - s[:, 0]) ** 2 + (z[..., None] - s[:, 1]) ** 2 < s[:, 2] ** 2  # fmt: skip
        g = self.ground - (near * s[:, 3]).max(-1).T
        g = np.where(at == 2, self.ground - self.dark, g)
        im[HORIZON + 1 :] = np.where(far[:, None] >= wall[None], self.wall, g)
        return (im + self.rng.normal(0, 0.05, im.shape)).astype(np.float32)


class Teacher:
    """Knows the whole map: the shortest way to the goal with a little room to everything closed."""

    def __init__(self, scene):
        self.x0, self.z0 = -70, -30
        x, z = np.meshgrid(np.arange(-70, 71.0), np.arange(-30, 131.0), indexing="ij")
        shut = np.zeros(x.shape, bool)
        for a, b in ((0, 0), (0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8)):
            shut |= scene.kinds(x + a, z + b) > 0
        goal = scene.land.goal
        self.far = np.full(x.shape, 1e9)
        k = round(goal[0]) + 70, round(goal[1]) + 30
        self.far[k], todo = 0.0, [(0.0, k)]
        while todo:
            d, q = heapq.heappop(todo)
            if d > self.far[q]:
                continue
            for i, j in om.STEPS:
                r = q[0] + i, q[1] + j
                if 0 <= r[0] < 141 and 0 <= r[1] < 161 and not shut[r]:
                    e = d + math.hypot(i, j)
                    if e < self.far[r]:
                        self.far[r] = e
                        heapq.heappush(todo, (e, r))

    def way(self, p):
        q = round(p[0]) + 70, round(p[1]) + 30
        if not (0 <= q[0] < 141 and 0 <= q[1] < 161) or self.far[q] > 1e8:
            return None
        for _ in range(3):
            around = [(q[0] + i, q[1] + j) for i, j in om.STEPS if 0 <= q[0] + i < 141 and 0 <= q[1] + j < 161]  # fmt: skip
            q = min([q, *around], key=lambda r: self.far[r])
        dx, dz = q[0] - 70 - p[0], q[1] - 30 - p[1]
        return math.degrees(math.atan2(-dx, dz))


def make_world(seed):
    rng = random.Random(seed)
    land = Land(rng)
    while not land.solvable():
        land = Land(rng)
    return Scene(land, seed)


def lessons(n: int, seed: int):
    """Pictures from everywhere in many worlds (20 in each), with both answers."""
    rng, out = random.Random(seed), []
    k = 0
    while len(out) < n:
        scene = make_world(100000 * (seed + 1) + k)
        teacher, k, got = Teacher(scene), k + 1, 0
        while got < 20 and len(out) < n:
            p = rng.uniform(-40, 40), rng.uniform(0, 105)
            way = teacher.way(p)
            if way is None or scene.land.closed(p):
                continue
            goal = scene.land.goal
            mark = math.degrees(math.atan2(p[0] - goal[0], goal[1] - p[1]))
            # half the time as she would look while walking, else anywhere
            yaw = way + rng.gauss(0, 25) if rng.random() < 0.5 else rng.uniform(-180, 180)  # fmt: skip
            out.append((scene.picture(p, yaw), scene.metres(p, yaw), om.wrap(mark - yaw), om.wrap(way - yaw)))  # fmt: skip
            got += 1
    x, far, mark, way = (np.array(v, np.float32) for v in zip(*out))
    return torch.from_numpy(x)[:, None], torch.from_numpy(far), torch.from_numpy(mark), torch.from_numpy(way)  # fmt: skip


class Net(nn.Module):
    def __init__(self, extra: int, answers: int):
        super().__init__()
        self.body = nn.Sequential(nn.Conv2d(1, 12, 3, 2, 1), nn.ReLU(), nn.Conv2d(12, 24, 3, 2, 1), nn.ReLU(), nn.Flatten(), nn.Dropout(0.2), nn.Linear(24 * 50, 64), nn.ReLU())  # fmt: skip
        self.head = nn.Sequential(nn.Linear(64 + extra, 64), nn.ReLU(), nn.Linear(64, answers))  # fmt: skip

    def forward(self, x, extra=None):
        h = self.body(x - 0.5)
        return self.head(h if extra is None else torch.cat([h, extra], 1))


def direction(deg):
    a = torch.deg2rad(deg)
    return torch.stack([torch.sin(a), torch.cos(a)], 1)


def learn(kind: str, data, seed: int, steps: int = 700):
    torch.manual_seed(seed)
    x, far, mark, way = data
    m = Net(2, TURNS) if kind == "keys" else Net(0, len(SIDES) * len(WITHIN))
    opt = torch.optim.AdamW(m.parameters(), 2e-3, weight_decay=0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=steps)
    m.train()
    for _ in range(steps):
        k = torch.randint(len(x), (64,))
        flip = torch.rand(64) < 0.5  # seen in a mirror left is right, for both
        xx = torch.where(flip[:, None, None, None], x[k].flip(3), x[k])
        xx = xx + torch.randn(64, 1, 1, 1) * 0.05
        if kind == "keys":
            s = torch.where(flip, -1.0, 1.0)
            goal = (torch.round(way[k] * s / (360 / TURNS)) % TURNS).long()
            loss = nn.functional.cross_entropy(m(xx, direction(mark[k] * s)), goal)
        else:
            f = torch.where(flip[:, None], far[k].flip(1), far[k])
            y = (f[:, :, None] <= torch.tensor(WITHIN)).float().flatten(1)
            loss = nn.functional.binary_cross_entropy_with_logits(m(xx), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
        plan.step()
    return m.eval()


@torch.no_grad()
def play(kind: str, m, scene, seed: int, seconds: int = 120) -> str:
    rng, land = random.Random(seed), scene.land
    nav = om.Navigator(late=0.8, weigh=40.0, careful=1.0) if kind == "full" else None
    p, yaw, held, was, way, walk = (0.0, 0.0), 0.0, False, [], 0.0, False
    for tick in range(seconds * 10):
        d = math.dist(p, land.goal)
        if d <= 4:
            return "arrived"
        true = math.degrees(math.atan2(p[0] - land.goal[0], land.goal[1] - p[1]))
        off, said = om.wrap(true - yaw), None
        if tick % 3 == 0:
            x = torch.from_numpy(scene.picture(p, yaw))[None, None]
            if kind == "keys":
                k = int(m(x, direction(torch.tensor([off]))).argmax())
                way = yaw + om.wrap(k * 360 / TURNS)
            else:
                s = m(x)[0].view(len(SIDES), -1)
                said = {side: float(s[i, -1]) for i, side in enumerate(SIDES)}
        if kind == "physics" and said:
            # the way nearest to the marker that is not closed; nothing free in view: turn on
            free = [side for side in SIDES if said[side] < -1.0]
            way = yaw - min(free, key=lambda q: abs(om.wrap(-q - off))) if free else yaw + 60  # fmt: skip
            if free and abs(off) <= 45 and all(said[q] < -1.0 for q in SIDES if abs(om.wrap(-q - off)) < 23):  # fmt: skip
                way = true
            if abs(off) > 90 and 0 in free:
                way = true
        if nav:
            moving = sum(was) >= 2 if len(was) == 8 else None
            if moving is False:
                was = []
            sees = abs(off) < 45
            way, walk = nav.step(tick / 10, yaw, true + rng.gauss(0, 0.4) if sees else None, moving, said, held, round(d) if sees and rng.random() < 0.5 else None)  # fmt: skip
        turn = 5.5 if way is None else max(-20, min(20, om.wrap(way - yaw)))
        if not nav:
            walk = abs(om.wrap(way - yaw)) < 15
        if not walk or abs(turn) >= 4 or not nav:
            yaw = yaw + turn
            if abs(turn) >= 4:
                was = []
        held = walk
        if walk:
            q = om.ahead(p, yaw, 0.4 * (1 - rng.uniform(0, 0.18)))
            if land.inside(land.hole, q):
                return "fell"
            on = not land.inside(land.wall, q)
            p, was = (q if on else p), (was + [on])[-8:]
    return "too late"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lessons", type=int, nargs="+", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--worlds", required=True)
    ap.add_argument("--players", nargs="+", default=["keys", "physics", "full"])
    a = ap.parse_args()
    torch.set_num_threads(1)
    lo, hi = map(int, a.worlds.split("-"))
    for n in a.lessons:
        data = lessons(n, a.seed)
        nets = {k: learn(k, data, a.seed) for k in ("keys", "metres")}
        for w in range(lo, hi + 1):
            r = {k: play(k, nets["keys" if k == "keys" else "metres"], make_world(w), w) for k in a.players}  # fmt: skip
            print(json.dumps({"lessons": n, "seed": a.seed, "world": w, **r}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
