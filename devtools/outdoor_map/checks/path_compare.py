"""Practice check: how well does she keep to a winding path? Made-up worlds, no game.

    python devtools/outdoor_map/checks/path_compare.py 421-424 [seconds]

The same worlds three times: as it is, with the early road hint, and with --paths. A winding path starts next to her.
``on_path``: share of the walking time within 6 small-map pixels of the path, while less than 400 pixels of it are behind her;
``on_any``: the same for any path;
``along``: how far along it she got; ``bend``: degrees her walking direction changes a second.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import drive_explore as d  # noqa: E402
import pretend  # noqa: E402

ARMS = {"as it is": {}, "early": {"early_roads": True}, "paths": {"paths": True}}  # fmt: skip


class World(pretend.World):
    def __init__(self, seed):
        super().__init__(seed, lakes=5)
        r = np.random.default_rng(seed + 7000)
        way, p, line = r.uniform(0, 360), self.pos.copy(), [self.pos.copy()]
        for _ in range(130):
            way += r.uniform(-1, 1) * 28
            q = p + 4 * np.array(
                [math.sin(math.radians(way)), -math.cos(math.radians(way))]
            )
            if q.min() < 230 or q.max() > pretend.SIZE - 230:
                way += 120
                continue
            p = q
            line.append(p.copy())
        self.line = np.array(line)
        m = np.zeros(self.water.shape, np.uint8)
        cv2.polylines(m, [self.line.astype(np.int32)], False, 1, 5)
        self.water[cv2.dilate(m, np.ones((15, 15))) > 0] = 0  # a path is walkable
        self.im[(self.im == (170, 120, 40)).all(2) & (self.water == 0)] = (30, 112, 100)
        self.im[m > 0] = (110, 160, 160)
        self.rocks = [(c, s) for c, s in self.rocks if np.hypot(*(self.line - c).T).min() > s + 5]  # fmt: skip


def run(seed, seconds, more):
    w = World(seed)
    with tempfile.TemporaryDirectory() as t:
        a = SimpleNamespace(memory=None, out=Path(t), seconds=seconds, **more)
        clock = pretend._clock(w)
        s = d.run(a, pretend._cal(w), w.send, pretend.Stream(w, 0.1), clock=clock.perf_counter, sleep=clock.sleep)  # fmt: skip
        if (Path(t) / "error.txt").exists():
            raise SystemExit((Path(t) / "error.txt").read_text())
    p = np.array([v[1] for v in w.seen])
    any_path = (w.im == (110, 160, 160)).all(2).astype(np.uint8)
    any_path = cv2.dilate(any_path, np.ones((9, 9)))[tuple(p.astype(int).T[::-1])]
    gap = np.hypot(*(p[:, None] - w.line[None]).transpose(2, 0, 1))
    step = p[5:] - p[:-5]
    far = np.hypot(*step.T) > 0.3
    ang = np.degrees(np.arctan2(step[far, 0], -step[far, 1]))
    bend = np.abs((np.diff(ang) + 180) % 360 - 180).mean() if len(ang) > 1 else 0
    return {
        "on_any": round(float(any_path.mean()), 3),
        "on_path": round(float((gap.min(1) <= 6).mean()), 3),
        "along": int(gap.argmin(1)[gap.min(1) <= 6].max() * 4),
        "bend": round(float(bend), 1),
        "new": s["new_squares_this_run"],
        "wet_s": round(w.swam / 10, 1),
        "stopped": s["stopped"][:40],
    }


if __name__ == "__main__":
    lo, hi = (int(v) for v in sys.argv[1].split("-"))
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 120
    for seed in range(lo, hi + 1):
        for arm, more in ARMS.items():
            if len(sys.argv) > 3 and arm not in sys.argv[3].split(","):
                continue
            print(json.dumps({"world": seed, "arm": arm, **run(seed, seconds, more)}), flush=True)  # fmt: skip
