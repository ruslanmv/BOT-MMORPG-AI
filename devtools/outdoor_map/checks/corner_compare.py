"""Practice check of a change for walls of rock: three bumps in a corner send her out along her trail: the same made-up lands with long walls of rock, with it and without it. No game.

    python devtools/outdoor_map/checks/ridge_compare.py 501-504 SECONDS [plain]

``hits``: how often she walked against rock. Not a Genshin result: it finds mistakes in the logic.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import modes_compare as mc  # noqa: E402

detect = mc.d.detect


def land(seed: int, walls: int = 7):
    """Seven mountain sides, 90 to 160 pixels long, 25 to 110 pixels from the start."""
    w, r = mc.World(seed), np.random.default_rng(seed + 21000)
    w.foes = []
    for _ in range(walls):
        a, far, turn = r.uniform(0, 2 * np.pi), r.uniform(25, 110), r.uniform(0, np.pi)
        mid = w.pos + far * np.array([np.sin(a), -np.cos(a)])
        for k in np.arange(-0.5, 0.5, 0.07) * r.uniform(90, 160):
            p = mid + k * np.array([np.sin(turn), -np.cos(turn)]) + r.uniform(-2, 2, 2)
            if np.hypot(*(p - w.pos)) > 16:
                w.rocks.append((p, 7.0))
    return w


def compare(seed: int, seconds: float = 240.0) -> dict:
    row = {"world": seed}
    for name, off in (("without", True), ("with", False)):
        hits, add = [], detect.Blocked.add

        def count(self, *a, **k):
            hits.append(1)
            add(self, *a, **k)

        real = mc.types.SimpleNamespace
        make = lambda **k: real(**(k | {"leave_corners": not off} if "seconds" in k else k))  # noqa: E731
        with mock.patch.object(mc.types, "SimpleNamespace", make), mock.patch.object(detect.Blocked, "add", count):
            s = mc.run(seed, "exploration", seconds, w=land(seed, WALLS))
        row[name] = {"new": s["new"], "hits": len(hits), "stopped": s["stopped"]}
    return row


WALLS = 0 if "plain" in sys.argv else 7
if __name__ == "__main__":
    a, b = map(int, sys.argv[1].split("-"))
    for seed in range(a, b + 1):
        print(json.dumps(compare(seed, float(sys.argv[2]))), flush=True)
