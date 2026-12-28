"""Land with wide slopes like the game's: they can't be crossed on foot, can't be passed on either side near by, and the small map does not show them. Dev only, no game.

    python devtools/rocky/slopes.py today,both,far FIRST END [OUT.jsonl] [--slopes 45]

Why: the single stones of bench.py can be walked round, and a change that passed there brought nothing in 12 live runs (2026-12-28). In the game climbs come in bursts,
25 in 3 minutes at one spot. Here she climbs a slope slowly, gets tired after a while and slides back to its foot, and the next try beside it is the same slope again.

NOT READY: today's explorer climbs at most 5 times at one spot here, live 25 times. The PC's numbers about that spot are asked for; no result until they are built in.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import pretend  # noqa: E402

SLOPES = 45
TIRED = 12.0  # seconds she can climb


class Slopes(bench.Rocky):
    """The stones of ``Rocky`` (a third of them) and ``SLOPES`` bent bands, 60 to 220 map pixels long and 8 to 26 wide."""

    def __init__(self, seed: int):
        super().__init__(seed)
        r = np.random.default_rng(seed + 40_000_000)
        keep = r.random(len(self.wide)) < 0.33
        points, wide = [self.at[keep]], [self.wide[keep]]
        for _ in range(SLOPES):
            p, a, w = r.uniform(140, pretend.SIZE - 140, 2), r.uniform(0, 2 * math.pi), r.uniform(4, 13)  # fmt: skip
            line = []
            for _ in range(int(r.uniform(60, 220) / 3)):
                line.append(p.copy())
                a += r.normal(0, 0.12)
                p = p + 3 * np.array([math.cos(a), math.sin(a)])
            line = np.array(line)
            if np.hypot(*(line - self.start).T).min() > w + 12:
                points.append(line)
                wide.append(np.full(len(line), w))
        self.at, self.wide = np.concatenate(points), np.concatenate(wide)
        self.since, self.places = 0.0, []  # (time, where) of every climb

    def walk(self, way: float, dt: float) -> None:
        before = self.climbs
        super().walk(way, dt)
        if self.climbs > before:
            self.places.append((self.t, *self.pos))
            self.since = 0.0
        if self.climb:
            self.since += dt
            if self.since > TIRED:  # too tired: she slides back to the foot
                self.climb, self.pos, self.falls_till = False, self.foot.copy(), self.t + 0.8  # fmt: skip


def bursts(places) -> int:
    """The most climbs within 3 minutes at one spot (30 map pixels)."""
    p = np.array(places).reshape(-1, 3)

    def near(q):
        close = np.hypot(*(p[:, 1:] - q[1:]).T) < 30
        return close & (np.abs(p[:, 0] - q[0]) < 90)

    return max((int(near(q).sum()) for q in p), default=0)


def one(job) -> dict:
    global SLOPES
    *job, SLOPES = job  # the worker processes begin with the file's own number
    made = []

    class Kept(Slopes):
        def __init__(self, seed):
            super().__init__(seed)
            made.append(self)

    bench.Rocky, keep = Kept, bench.Rocky
    try:
        r = bench.one(job)
    finally:
        bench.Rocky = keep
    return r | {"burst": bursts(made[-1].places)}


if __name__ == "__main__":
    import json
    from multiprocessing import Pool

    args = sys.argv[1:]
    if "--slopes" in args:
        i = args.index("--slopes")
        SLOPES, args = int(args[i + 1]), args[:i] + args[i + 2 :]
    if len(args) < 3:
        sys.exit(__doc__)
    if len(args) > 3 and Path(args[3]).exists():
        sys.exit(f"{args[3]} is already there: the test is played once")
    jobs = [(n, s, SLOPES) for s in range(int(args[1]), int(args[2])) for n in args[0].split(",")]  # fmt: skip
    with Pool(4) as pool:
        rows = sorted(pool.imap_unordered(one, jobs), key=lambda r: (r["world"], r["memory"]))  # fmt: skip
    if len(args) > 3:
        Path(args[3]).write_text("".join(json.dumps(r) + "\n" for r in rows))
    for name, t in bench.table(rows).items():
        x = sorted((r["burst"] for r in rows if r["memory"] == name), reverse=True)
        print(name, json.dumps(t | {"biggest_bursts": x[:6]}))
