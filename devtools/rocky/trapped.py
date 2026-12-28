"""She stands in the pocket already: how long until she is out? Dev only, no game.

    python devtools/rocky/trapped.py today,count,ways,ways+count FIRST END [OUT.jsonl]

The spot of 25 climbs as measured (pockets.py has the numbers): rock all round for 9 to 13 map pixels, room for one or two steps in the middle, one way out of about 45 degrees, and
often a road in sight behind the rock. 150 seconds a world; "out" is 22 pixels from the middle.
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
import pockets  # noqa: E402

OUT_PX, LONG = 22.0, 150


class Trapped(pockets.Pockets):
    def __init__(self, seed: int):
        super().__init__(seed)
        r = np.random.default_rng(seed + 70_000_000)
        c = self.start
        a, b, room = r.uniform(9.5, 13), r.uniform(9.5, 13), r.uniform(1.5, 3.5)
        self.way = float(r.uniform(0, 360))  # the way out
        d = np.array([math.sin(math.radians(self.way)), -math.cos(math.radians(self.way))])  # fmt: skip
        g = np.arange(-15, 16, 1.0)
        p = np.array([(x, y) for x in g for y in g])
        along, off = p @ d, np.abs(p @ np.array([-d[1], d[0]]))
        rock = ((p[:, 0] / a) ** 2 + (p[:, 1] / b) ** 2 < 1) & (np.hypot(*p.T) > room + 0.8)  # fmt: skip
        rock &= ~((along > 0) & (off < 2.6 + 0.25 * along))
        near = np.hypot(*(self.at - c).T) < 30
        self.at = np.concatenate([self.at[~near], c + p[rock]])
        self.wide = np.concatenate([self.wide[~near], np.full(int(rock.sum()), 0.8)])
        self.water[int(c[1]) - 60 : int(c[1]) + 60, int(c[0]) - 60 : int(c[0]) + 60] = 0
        if r.random() < 0.7:  # a road behind the rock
            turn = math.radians(self.way + 180 + r.uniform(-100, 100))
            e = np.array([math.sin(turn), -math.cos(turn)])
            m, s = c + e * r.uniform(16, 24), np.array([-e[1], e[0]]) * 60
            cv2.line(self.im, tuple(int(v) for v in m - s), tuple(int(v) for v in m + s), (110, 160, 160), 5)  # fmt: skip
        self.out_at, self.climbs_in = None, 0

    def walk(self, way: float, dt: float) -> None:
        super().walk(way, dt)
        if self.out_at is None:
            self.climbs_in = self.climbs
            if np.hypot(*(self.pos - self.start)) > OUT_PX:
                self.out_at = self.t


def one(job) -> dict:
    made = []

    class Kept(Trapped):
        def __init__(self, seed):
            super().__init__(seed)
            made.append(self)

    keep = pockets.Pockets, bench.SECONDS
    pockets.Pockets, bench.SECONDS = Kept, LONG
    try:
        r = pockets.one(job)
    finally:
        pockets.Pockets, bench.SECONDS = keep
    w = made[-1]
    return {"memory": job[0], "world": job[1], "out_s": None if w.out_at is None else round(w.out_at, 1), "climbs_in": w.climbs_in, "stopped": r["stopped"]}  # fmt: skip


def table(rows) -> None:
    for name in dict.fromkeys(r["memory"] for r in rows):
        x = [r for r in rows if r["memory"] == name]
        t = [r["out_s"] if r["out_s"] is not None else LONG for r in x]
        print(f"{name:12} out {sum(r['out_s'] is not None for r in x)} of {len(x)}, mean {np.mean(t):.1f} s, half within {np.median(t):.1f} s, climbs {np.mean([r['climbs_in'] for r in x]):.1f} (most {max(r['climbs_in'] for r in x)}), "
              f"ended early {sum(r['out_s'] is None and 'time' not in (r['stopped'] or '') for r in x)}", flush=True)  # fmt: skip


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
    table(rows)
