"""Made-up worlds with walls, holes and eyes that err like the real ones: is it better to obey each look or to weigh them? No game.

    python devtools/open_world/eyes_practice.py 100-139
"""

from __future__ import annotations

import argparse
import json
import math
import random

import own_map as om

FOUND, ALARM = 0.72, 0.07  # the eyes on the choosing worlds, 2026-12-29
APART = 2.09  # the same eyes with their score: closed and open lie so many standard deviations apart (AUC 0.93)
CAREFUL = (0.0, 1.0, 2.0)
SAME = 0.5  # so often a look errs exactly like the last one at this place (looks a moment apart are alike)


class Land:
    def __init__(self, rng):
        self.goal = (rng.uniform(-30, 30), rng.uniform(80, 110))
        self.wall, self.hole = [], []
        for many, store, wide in ((9, self.wall, (4, 14)), (7, self.hole, (3, 9))):
            while len(store) < many:
                x, z = rng.uniform(-45, 45), rng.uniform(10, 105)
                a, b = rng.uniform(*wide), rng.uniform(1.5, 6)
                if math.dist((x, z), self.goal) > 14 + a:
                    store.append((x - a, x + a, z - b, z + b))

    @staticmethod
    def inside(boxes, p) -> bool:
        return any(a < p[0] < b and c < p[1] < d for a, b, c, d in boxes)

    def closed(self, p) -> bool:
        return self.inside(self.wall, p) or self.inside(self.hole, p)

    def solvable(self) -> bool:
        todo, been = [(0, 0)], {(0, 0)}
        while todo:
            q = todo.pop()
            if math.dist(q, self.goal) < 4:
                return True
            for d in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                r = q[0] + d[0], q[1] + d[1]
                if r not in been and abs(r[0]) < 70 and -30 < r[1] < 130 and not self.closed(r):  # fmt: skip
                    been.add(r)
                    todo.append(r)
        return False


def play(land, seed, weigh, eyes="yes or no", careful=0.0) -> str:
    rng, nav = random.Random(seed), om.Navigator(late=0.8, weigh=weigh, careful=careful)
    p, yaw, held, was, last = (0.0, 0.0), 0.0, False, [], {}
    for tick in range(1200):
        d = math.dist(p, land.goal)
        if d <= 4:
            return "arrived"
        true = math.degrees(math.atan2(p[0] - land.goal[0], land.goal[1] - p[1]))
        sees = abs(om.wrap(true - yaw)) < 45
        said = None
        if eyes and tick % 3 == 0:
            said = {}
            for s in (-45, 0, 45):
                shut = any(land.closed(om.ahead(p, yaw - s, f)) for f in (1, 2, 3, 4))
                key = om.cell(om.ahead(p, yaw - s, 3.6)), shut
                if key not in last or rng.random() > SAME:
                    if eyes == "score":
                        last[key] = APART * rng.gauss(APART * shut, 1) - APART**2 / 2
                    else:
                        last[key] = rng.random() < (FOUND if shut else ALARM)
                said[s] = last[key]
        moving = sum(was) >= 2 if len(was) == 8 else None
        if moving is False:
            was = []
        way, walk = nav.step(tick / 10, yaw, true + rng.gauss(0, 0.4) if sees else None, moving, said, held, round(d) if sees and rng.random() < 0.5 else None)  # fmt: skip
        turn = 5.5 if way is None else max(-20, min(20, om.wrap(way - yaw)))
        if not walk or abs(turn) >= 4:
            yaw, was = yaw + turn, []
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
    ap.add_argument("seeds")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-"))
    for seed in range(lo, hi + 1):
        rng = random.Random(seed)
        land = Land(rng)
        while not land.solvable():
            land = Land(rng)
        r = {"seed": seed, "no eyes": play(land, seed, 0, None), "obeys": play(land, seed, 0)}  # fmt: skip
        r |= {"weighs yes/no": play(land, seed, 40)}
        r |= {f"weighs scores, careful {c}": play(land, seed, 40, "score", c) for c in CAREFUL}  # fmt: skip
        print(json.dumps(r), flush=True)


if __name__ == "__main__":
    main()
