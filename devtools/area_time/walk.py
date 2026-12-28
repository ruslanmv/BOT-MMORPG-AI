"""The real walking explorer in areas of very different size and roughness, 20 minutes each: when was each new square found? Dev only, no game.

    python devtools/area_time/walk.py FIRST END OUT.jsonl [SECONDS]

One line an area: {"area", "size", "minutes", "ended", "found": [seconds of every new square]}. The leaving rules are played over these logs by rules.py.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rocky"))
import bench  # noqa: E402
import pretend  # noqa: E402

FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)
CLIFF = 4.0


class Area(bench.Rocky):
    """Land closed in by water one can see and cliffs one can't: from a beach of 40 map pixels to open country. The stones are the ones of rocky/bench.py, from few to all."""

    def __init__(self, seed: int):
        super().__init__(seed)
        r = np.random.default_rng(seed + 50_000_000)
        keep = r.random(len(self.wide)) < r.uniform(0.05, 1.0)
        self.size = float(np.exp(r.uniform(math.log(40), math.log(500))))
        turn = np.linspace(0, 2 * math.pi, 721)[:-1]
        far = np.ones(720)
        for k in range(1, 6):
            far += r.normal(0, 0.28 / k) * np.cos(k * turn + r.uniform(0, 2 * math.pi))
        far = np.maximum(far, 0.35) * self.size
        edge = self.start + np.c_[np.sin(turn) * far, -np.cos(turn) * far]
        water = np.zeros(720, bool)  # which parts of the edge are water, which cliff
        for _ in range(int(r.integers(0, 4))):
            a, n = int(r.integers(720)), int(r.integers(60, 300))
            water[np.arange(a, a + n) % 720] = True
        gap = np.zeros(720, bool)  # a way out, on half of the areas
        if r.random() < 0.5:
            a = int(r.integers(720))
            gap[np.arange(a, a + int(r.integers(8, 40))) % 720] = True
        band = np.zeros_like(self.water)
        out = self.start + (edge - self.start) * 1.35
        for i in range(720):
            j = (i + 1) % 720
            if water[i] and not gap[i]:
                cv2.fillConvexPoly(band, np.round([edge[i], edge[j], out[j], out[i]]).astype(np.int32), 1)  # fmt: skip
        self.water[band > 0] = 1
        self.im[band > 0] = (170, 120, 40)
        walls = []
        for i in np.flatnonzero(~water & ~gap):
            a, b = edge[i], edge[(i + 1) % 720]
            for f in np.arange(0, 1, CLIFF / max(CLIFF, float(np.hypot(*(b - a))))):
                walls.append(a + (b - a) * f)
        walls = np.array(walls).reshape(-1, 2)
        inside = (walls.min(1) > 0) & (walls.max(1) < pretend.SIZE)
        self.at = np.concatenate([self.at[keep], walls[inside]])
        self.wide = np.concatenate([self.wide[keep], np.full(int(inside.sum()), CLIFF)])


def one(job) -> dict:
    seed, seconds = job
    d, w, found = bench.drive_explore, Area(seed), []  # fmt: skip
    real = d.memory.Coverage.walk

    def walk(self, a, b):
        n = real(self, a, b)
        found.extend([round(w.t, 1)] * n)
        return n

    cal = types.SimpleNamespace(crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None)  # fmt: skip
    with tempfile.TemporaryDirectory() as out, mock.patch.object(d.memory.Coverage, "walk", walk):  # fmt: skip
        a = types.SimpleNamespace(memory=None, seconds=seconds, out=Path(out))
        s = d.run(a, cal, w.send, bench.Pictures(w, 0.15), clock=lambda: w.t, sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
    return {"area": seed, "size": round(w.size), "minutes": round(w.t / 60, 2), "ended": s.get("stopped"), "found": found}  # fmt: skip


if __name__ == "__main__":
    from multiprocessing import Pool

    if len(sys.argv) < 4:
        sys.exit(__doc__)
    out = Path(sys.argv[3])
    if out.exists():
        sys.exit(f"{out} is already there: new areas are walked once")
    seconds = float(sys.argv[4]) if len(sys.argv) > 4 else 1200.0
    with Pool(4) as pool, out.open("w") as f:
        for r in pool.imap_unordered(one, [(s, seconds) for s in range(int(sys.argv[1]), int(sys.argv[2]))]):  # fmt: skip
            f.write(json.dumps(r) + "\n")
            f.flush()
            n = len(r["found"])
            by = [sum(120 * k <= t < 120 * (k + 1) for t in r["found"]) / 2 for k in range(int(r["minutes"] / 2) + 1)]  # fmt: skip
            print(r["area"], r["size"], r["minutes"], n, by, (r["ended"] or "")[:50], flush=True)  # fmt: skip
