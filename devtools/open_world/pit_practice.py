"""Paired synthetic practice only. No game files or world IDs. Run this file to print both batches."""

import math
import random
from collections import deque

import own_map as om


class Land:
    def __init__(self, rng):
        self.depth = rng.randint(4, 7)
        self.width = rng.randint(8, 14)
        self.start = rng.randint(12, 21)
        self.end = self.start + rng.randint(16, 27)
        self.side = rng.choice([-1, 0, 1])
        self.gate = (
            rng.randint(self.start + 4, self.end - 4)
            if self.side
            else rng.randint(-self.width + 3, self.width - 3)
        )
        self.lake = (rng.randint(-9, 9), self.end + 17, rng.randint(4, 8))
        self.goal = (rng.randint(-6, 6), rng.randint(80, 100))

    def height(self, p):
        x, z = p
        if abs(x) < self.width and self.start <= z < self.end:
            return -self.depth
        across, out = (
            (z, self.side * x - self.width) if self.side else (x, z - self.end)
        )
        if abs(across - self.gate) <= 2 and 0 <= out < self.depth:
            return min(0, -self.depth + 1 + int(out))
        return 0

    def wet(self, p):
        x, z, r = self.lake
        return math.dist(p, (x, z)) <= r


def play(land, seed, trace=False):
    rng = random.Random(seed)
    nav = om.Navigator(late=0.8)
    p, yaw, held, moved = (0.0, 0.0), 0.0, False, True
    motion = deque(maxlen=8)
    hits = falls = 0
    # Water samples from a simulated north-facing round map taken at the start.
    water = [
        (i, j) for i in range(-24, 25, 2) for j in range(20, 69, 2) if land.wet((i, j))
    ]
    nav.ground(0.0, *zip(*water), [True] * len(water))
    for tick in range(1200):
        d = math.dist(p, land.goal)
        if d <= 4:
            return True, falls, nav
        true = math.degrees(math.atan2(p[0] - land.goal[0], land.goal[1] - p[1]))
        sees = abs(om.wrap(true - yaw)) < 45
        noise, read, slip = rng.gauss(0, 0.4), rng.random(), rng.uniform(0, 0.18)
        moving = sum(motion) >= 2 if len(motion) == 8 else None
        if moving is False:
            motion.clear()
        way, walk = nav.step(
            tick / 10,
            yaw,
            true + noise if sees else None,
            moving,
            held=held,
            metres=round(d) if sees and read < 0.5 else None,
        )
        if trace and hits != len(nav.tried):
            hits = len(nav.tried)
            print(
                tick / 10,
                *(tuple(round(v, 1) for v in q) for q in (p, nav.p)),
                round(yaw % 360),
                round(way % 360) if way is not None else None,
            )
        turn = 5.5 if way is None else max(-20, min(20, om.wrap(way - yaw)))
        if not walk or abs(turn) >= 4:
            yaw += turn
            motion.clear()
        held = walk
        if walk:
            q = om.ahead(p, yaw, 0.4 * (1 - slip))
            up = land.height(q) - land.height(p)
            moved = up <= 1 and not land.wet(q)
            if moved:
                falls += up < -3
                p = q
            motion.append(moved)
    return False, falls, nav


def batch(seed):
    rng = random.Random(seed)
    for i in range(40):
        land = Land(rng)
        ok, falls, nav = play(land, 100 * seed + i)
        print(seed, i, land.side, int(ok), falls, len(nav.tried), flush=True)


if __name__ == "__main__":
    for seed in (41, 73):
        batch(seed)
