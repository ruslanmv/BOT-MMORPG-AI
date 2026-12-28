"""Pockets between rocks, as measured in the game: does she find the way out? Dev only, no game.

    python devtools/rocky/pockets.py today,count FIRST END [OUT.jsonl]

The PC's numbers for the spot with 25 climbs in 3 minutes (2026-12-28): all climbs within 19 x 26 map pixels, one climb place 0.1 to 2.6 pixels from the next, ways tried 0, 45, 180,
225, 270 and 315, never 90 or 135, out by teleport only. She had walked in, so there was a way out. In the code: a way within 50 degrees of a wall met here counts as a wall too, so the
walls at 45 and 180 closed 90 and 135 without a try, and a wall hit ten times weighs no more than one hit once.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import pretend  # noqa: E402
from patches import Patches  # noqa: E402

TIRED = 12.0


class Count(Patches):
    """Every time a way fails here it weighs more; a way beside a wall, not tried yet, weighs less than the wall itself."""

    BESIDE, SAME = 0.5, 1.0

    def __init__(self, *a, beside: float = 0.5, same: float = 1.0, **k):
        super().__init__(*a, **k)
        self.beside, self.same = beside, same

    def blocked(self, pos, way_deg: float, wide: float = 50.0) -> float:
        if not super().blocked(pos, way_deg, wide):
            return 0.0
        p0, n = np.asarray(pos, float), 0
        for p, w in self.walls:
            n += np.linalg.norm(np.asarray(p) - p0) < self.near_px and abs((w - way_deg + 180) % 360 - 180) < 22  # fmt: skip
        return self.beside if n == 0 else 1.0 + self.same * (n - 1)


class Pockets(bench.Rocky):
    def __init__(self, seed: int):
        super().__init__(seed)
        r = np.random.default_rng(seed + 60_000_000)
        keep = r.random(len(self.wide)) < 0.25
        points, wide = [self.at[keep]], [self.wide[keep]]
        self.pockets = []
        for _ in range(170):
            c, a, b = r.uniform(150, pretend.SIZE - 150, 2), r.uniform(8, 14), r.uniform(8, 14)  # fmt: skip
            if np.hypot(*(c - self.start)) < 30:
                continue
            turn, way, open_ = r.uniform(0, math.pi), r.uniform(0, 2 * math.pi), math.radians(r.uniform(45, 100))  # fmt: skip
            t = np.arange(0, 2 * math.pi, 0.15)
            t = t[np.abs((t - way + math.pi) % (2 * math.pi) - math.pi) > open_ / 2]
            x, y = (a + 4) * np.cos(t), (b + 4) * np.sin(t)
            points.append(c + np.c_[x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)])  # fmt: skip
            wide.append(np.full(len(t), 4.0))
            self.pockets.append((*c, max(a, b) + 4))
            if (
                r.random() < 0.5
            ):  # a road runs past behind it, where there is no way through
                behind = c - np.array([math.cos(way + turn), math.sin(way + turn)]) * (max(a, b) + 16)  # fmt: skip
                along = np.array([-math.sin(way + turn), math.cos(way + turn)]) * 70
                ends = [tuple(int(v) for v in behind + s * along) for s in (-1, 1)]
                line = np.zeros(self.water.shape, np.uint8)
                cv2.line(line, *ends, 1, 5)
                self.im[(line > 0) & (self.water == 0)] = (110, 160, 160)
        self.at, self.wide = np.concatenate(points), np.concatenate(wide)
        self.since, self.places = 0.0, []

    def walk(self, way: float, dt: float) -> None:
        before = self.climbs
        super().walk(way, dt)
        if self.climbs > before:
            self.places.append((self.t, *self.pos))
            self.since = 0.0
        if self.climb:
            self.since += dt
            if self.since > TIRED:
                self.climb, self.pos, self.falls_till = False, self.foot.copy(), self.t + 0.8  # fmt: skip


def bursts(places) -> int:
    """The most climbs within 3 minutes at one spot of 26 map pixels."""
    p = np.array(places).reshape(-1, 3)
    return max((int(((np.hypot(*(p[:, 1:] - q[1:]).T) < 13) & (np.abs(p[:, 0] - q[0]) < 90)).sum()) for q in p), default=0)  # fmt: skip


def one(job) -> dict:
    made = []

    class Kept(Pockets):
        def __init__(self, seed):
            super().__init__(seed)
            made.append(self)

    name, seed = job
    parts = name.split(
        "+"
    )  # "ways+count": the change to the explorer and the memory of walls
    kinds = {"count": (0.5, 1.0), "beside": (0.5, 0.0), "same": (1.0, 1.0), "strong": (0.3, 2.0)}  # fmt: skip
    keep = bench.Rocky, bench.Patches
    bench.Rocky = Kept
    if kind := next((p for p in parts if p in kinds), None):
        b, s = kinds[kind]
        bench.Patches = lambda *a, **k: Count(*a, beside=b, same=s, **k)
    try:
        r = bench.one((next((p for p in parts if p not in kinds), "today"), seed)) | {"memory": name}  # fmt: skip
    finally:
        bench.Rocky, bench.Patches = keep
    return r | {"burst": bursts(made[-1].places)}


if __name__ == "__main__":
    from multiprocessing import Pool

    args = sys.argv[1:]
    if len(args) < 3:
        sys.exit(__doc__)
    if len(args) > 3 and Path(args[3]).exists():
        sys.exit(f"{args[3]} is already there: the test is played once")
    jobs = [(n, s) for s in range(int(args[1]), int(args[2])) for n in args[0].split(",")]  # fmt: skip
    with Pool(4) as pool:
        rows = sorted(pool.imap_unordered(one, jobs), key=lambda r: (r["world"], r["memory"]))  # fmt: skip
    if len(args) > 3:
        Path(args[3]).write_text("".join(json.dumps(r) + "\n" for r in rows))
    for name, t in bench.table(rows).items():
        x = sorted((r["burst"] for r in rows if r["memory"] == name), reverse=True)
        print(name, json.dumps(t | {"biggest_bursts": x[:8]}), flush=True)
