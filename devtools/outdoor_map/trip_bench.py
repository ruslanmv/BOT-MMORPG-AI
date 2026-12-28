"""The planner against the explorer's own choice of ways, on made-up maps with lakes, roads and hidden rocks. No game.

python devtools/outdoor_map/trip_bench.py --maps 12
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect  # noqa: E402
import explore_live as ex  # noqa: E402
import memory  # noqa: E402
import trip as tp  # noqa: E402

SIZE = 900
LAND, ROAD, WATER, ROCK = (150, 190, 175), (120, 190, 215), (200, 140, 40), (150, 190, 175)  # BGR; rock looks like land  # fmt: skip


def world(seed: int):
    """A picture of the whole map, and where one can stand."""
    rng = np.random.default_rng(seed)
    noise = cv2.resize(
        rng.random((9, 9)).astype(np.float32),
        (SIZE, SIZE),
        interpolation=cv2.INTER_CUBIC,
    )
    wet = noise > np.quantile(noise, 0.68)
    pic = np.full((SIZE, SIZE, 3), LAND, np.uint8)
    pic[wet] = WATER
    pts = rng.integers(60, SIZE - 60, (7, 2))
    for a, b in zip(pts, pts[1:]):  # roads may cross a lake: a bridge
        cv2.line(pic, tuple(map(int, a)), tuple(map(int, b)), ROAD, 7)
    wet &= ~(pic == ROAD).all(2)
    rock = np.zeros((SIZE, SIZE), np.uint8)
    for x, y in rng.integers(0, SIZE, (70, 2)):
        cv2.circle(rock, (int(x), int(y)), int(rng.integers(5, 13)), 1, -1)
    rock[(pic == ROAD).all(2)] = 0
    free = ~wet & (rock == 0)
    free[:100] = free[-100:] = False
    free[:, :100] = free[:, -100:] = False
    pic[:4] = pic[-4:] = WATER
    _, lab, st, _ = cv2.connectedComponentsWithStats(
        free.astype(np.uint8), connectivity=4
    )
    big = lab == 1 + int(np.argmax(st[1:, 4]))
    ys, xs = np.nonzero(
        big & (cv2.distanceTransform(big.astype(np.uint8), cv2.DIST_L2, 3) > 8)
    )
    k = int(rng.integers(len(ys)))
    return pic, wet, free, big, np.array([xs[k], ys[k]], float)


def play(seed: int, how: str, seconds: float = 900.0, speed: float = 2.0) -> dict:
    pic, wet, free, big, p = world(seed)
    start, t, swims, stuck_n = p.copy(), 0.0, 0, 0
    cov, walls, loops, stuck, last = (
        memory.Coverage(),
        detect.Blocked(),
        memory.Loops(),
        {},
        None,
    )
    visited, given, target, age, dist = [np.zeros(2)], [], None, 0, math.inf
    trip = tp.Trip()
    trip.visit((0, 0))
    while t < seconds:
        pos = p - start
        x, y = int(p[0]), int(p[1])
        crop = pic[y - 96 : y + 96, x - 96 : x + 96]
        road, water = ex.colours(crop)
        if how == "planner":
            trip.see(pos, road, water, ex._DISC)
            deg = trip.way(pos)
            if deg is None:
                break
            way = round(deg / 45) * 45 % 360  # the keys know eight ways
            hold = 4.0 if ex.look_ahead(crop, way, 14, 40)[1] == 0 else 1.5
        else:  # the same lines as explore_live.explore
            if target is not None and age >= 4 and np.hypot(*(target - pos)) > dist - 4:
                given, target = (given + [target])[-12:], None
            if target is None or np.hypot(*(target - pos)) < 15 or age >= 12:
                target, age = ex.frontier(crop, pos, visited, given), 0
                dist = math.inf if target is None else float(np.hypot(*(target - pos)))
            elif age % 4 == 0:
                dist = float(np.hypot(*(target - pos)))
            age += 1
            aim = (
                None
                if target is None
                else math.degrees(math.atan2(target[0] - pos[0], -(target[1] - pos[1])))
                % 360
            )
            best = ex.choose(crop, pos, cov, 0, last, aim, stuck, walls)
            if best is None:
                break
            way, last = best[1], best[1]
            hold = ex.step_seconds(
                1.5, best[3], ex.look_ahead(crop, way, 14, 85)[1], stuck.get(way, 0) > 0
            )
        a, q = math.radians(way), p.copy()
        for _ in range(int(hold * speed * 2)):  # half a pixel at a time
            n = q + 0.5 * np.array([math.sin(a), -math.cos(a)])
            if wet[int(n[1]), int(n[0])]:
                swims += 1
                break
            if not free[int(n[1]), int(n[0])]:
                break
            q = n
        moved = float(np.hypot(*(q - p)))
        t += hold + 0.8  # the look costs 0.8 s
        bad = moved < 0.4 * hold * speed
        stuck_n += bad
        cov_new = cov.walk(pos, q - start)
        p = q
        visited.append(p - start)
        trip.visit(p - start)
        stuck[way] = stuck.get(way, 0) + 1.5 if bad else 0
        if bad:
            walls.add(pos, way)
            trip.block(p - start, way, 7)
        if loops.add(cov_new):
            target, age, stuck = None, 99, {}
    far = max(float(np.hypot(*v)) for v in visited)
    walked = sum(float(np.hypot(*(b - a))) for a, b in zip(visited, visited[1:]))
    return {"map": seed, "how": how, "squares": len(cov.cells), "explored": int(trip.been.sum()), "far": round(far), "walked": round(walked), "into_water": swims, "stuck": stuck_n, "minutes": round(t / 60, 1)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--maps", type=int, default=12)
    ap.add_argument("--first", type=int, default=0)
    a = ap.parse_args()
    rows = [
        play(s, how)
        for s in range(a.first, a.first + a.maps)
        for how in ("now", "planner")
    ]
    for r in rows:
        print(json.dumps(r))
    for how in ("now", "planner"):
        v = [r for r in rows if r["how"] == how]
        print(how, {k: round(float(np.mean([r[k] for r in v])), 1) for k in ("squares", "explored", "far", "walked", "into_water", "stuck")})  # fmt: skip
    for k in ("squares", "explored"):
        print(
            "planner better in",
            k,
            "on",
            sum(y[k] > x[k] for x, y in zip(rows[::2], rows[1::2])),
            "of",
            len(rows) // 2,
        )


if __name__ == "__main__":
    main()
