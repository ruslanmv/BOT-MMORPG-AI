"""Reproduce the offline practice comparison. No game, capture or input."""

import argparse
import math
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rock_risk as rr  # noqa: E402

# Counts per anonymized area: found, stuck, false alarms, walked on.
COUNTS = (
    (18, 19, 25, 570),
    (24, 25, 33, 388),
    (4, 4, 30, 324),
    (47, 51, 75, 633),
    (8, 8, 13, 302),
    (5, 5, 0, 96),
    (5, 5, 3, 232),
    (0, 0, 0, 301),
    (45, 56, 71, 904),
)
assert tuple(map(sum, zip(*COUNTS))) == (134 + 22, 147 + 26, 212 + 38, 3380 + 370)
ARMS = ("Blocked", "A", "A+B")
SCENES = ("perfect", "measured", "stress")


def rates_for(index, scene):
    if scene == "perfect":
        return rr.Rates(0.999, 0.001)
    if scene == "stress":
        return rr.Rates(0.85, 0.30)
    hit, stuck, false, moved = COUNTS[index]
    if not stuck:
        hit, stuck = (sum(r[i] for r in COUNTS) for i in (0, 1))
    if not moved:
        false, moved = (sum(r[i] for r in COUNTS) for i in (2, 3))
    return rr.Rates((hit + 1) / (stuck + 2), (false + 1) / (moved + 2))


def land(seed):
    """Same rectangles as eyes_practice.Land at e3e5471d, 2 units per cell."""
    rng = random.Random(f"rock-risk-practice-v1/{seed}")
    goal = rng.uniform(-30, 30), rng.uniform(80, 110)
    walls, holes = set(), set()
    for count, cells, wide in ((9, walls, (4, 14)), (7, holes, (3, 9))):
        while count:
            x, z = rng.uniform(-45, 45), rng.uniform(10, 105)
            a, b = rng.uniform(*wide), rng.uniform(1.5, 6)
            if math.dist((x, z), goal) <= 14 + a:
                continue
            count -= 1
            for i in range(math.floor((x - a) / 2) + 1, math.ceil((x + a) / 2)):
                for j in range(math.floor((z - b) / 2) + 1, math.ceil((z + b) / 2)):
                    cells.add((i, -j))
    return (round(goal[0] / 2), -round(goal[1] / 2)), walls, holes - walls


def play(arm, goal, walls, holes, area, rates, read):
    memory = rr.Blocked() if arm == "Blocked" else rr.RiskMap(area, rates)
    pos, heading, elapsed = (0, 0), 0, 0.0
    visits, tried, out = {pos}, set(), Counter()
    while elapsed < 360:
        if math.dist(pos, goal) < 2:
            out["arrivals"] = 1
            break
        step = rr.plan(
            memory,
            rr.pixels(pos),
            rr.pixels(goal),
            heading,
            read(pos),
            risk=arm == "A+B",
        )
        if step is None:
            break
        if step.brake:
            elapsed += 0.5  # stationary while turning, no translation
            out["brakes"] += 1
        elapsed += abs((step.way - heading + 180) % 360 - 180) / 450
        heading = step.way
        q = rr.cell(step.destination)
        crossed = {q}
        if pos[0] != q[0] and pos[1] != q[1]:
            crossed.update(((pos[0], q[1]), (q[0], pos[1])))
        if crossed & walls:
            out["bumps"] += 1
            out["repeats"] += int((pos, q) in tried)
            tried.add((pos, q))
            memory.add(rr.pixels(pos), heading, bump=True)
            elapsed += rr.BUMP
            continue
        elapsed += rr.WALK * math.dist(pos, q)
        if elapsed > 360:
            break
        if crossed & holes:
            out["falls"] = 1
            break
        pos = q
        visits.add(pos)
    out["squares"] = len(visits) - 1
    out["seconds"] = min(360, elapsed)
    return out


def trial(args):
    seed, scene = args
    goal, walls, holes = land(seed)
    area = seed % len(COUNTS)
    rates = rates_for(area, scene)

    @lru_cache(None)
    def read(pos):
        # Same answers at the same place independent of visit order.
        rng = random.Random(f"rock-risk-eyes-v1/{seed}/{pos}")

        def sense(truth):
            if scene == "perfect":
                return truth
            return rng.random() < (rates.found if truth else rates.false_alarm)

        view = {}
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                q = pos[0] + dx, pos[1] + dy
                if q != pos:
                    view[q] = sense(q in walls), sense(q in holes)
        return view

    return [play(arm, goal, walls, holes, area, rates, read) for arm in ARMS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", action="store_true")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    seeds = range(100, 160) if args.comparison else range(12)
    passed = True
    with ProcessPoolExecutor(args.workers) as pool:
        for scene in SCENES:
            rows = list(pool.map(trial, ((i, scene) for i in seeds)))
            totals = []
            for arm, part in zip(ARMS, zip(*rows)):
                c = sum(part, Counter())
                c["rate"] = 60 * c["squares"] / c["seconds"]
                totals.append(c)
                print(
                    scene,
                    arm,
                    len(part),
                    *(
                        c[key]
                        for key in ("arrivals", "falls", "bumps", "repeats", "brakes")
                    ),
                    round(c["rate"], 3),
                    flush=True,
                )
            base, a, b = totals
            if scene == "perfect":
                passed &= b["falls"] == 0 and b["arrivals"] >= 0.9 * len(seeds)
            if scene == "measured":
                passed &= (
                    b["arrivals"] - base["arrivals"] >= 0.1 * len(seeds)
                    and b["falls"] <= base["falls"]
                    and b["repeats"] <= base["repeats"]
                    and b["rate"] >= 0.9 * base["rate"]
                    and b["arrivals"] >= a["arrivals"]
                    and b["falls"] <= a["falls"]
                )
    print(
        "comparison" if args.comparison else "development", "pass" if passed else "fail"
    )


if __name__ == "__main__":
    main()
