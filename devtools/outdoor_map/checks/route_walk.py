"""Can the explorer walk a drawn line? Practice worlds, the real explorer, scored with the true place. See ROUTE_WALK.md.

    python devtools/outdoor_map/checks/route_walk.py clear|rocks FIRST LAST    # one line of JSON a world

The line has curves and ends in a sharp turn, like the owner's Test 01. "clear": no rock on the line. "rocks": rocks stay on it, so
she has to walk around them. The explorer gets only the line and minimap pictures.
"""

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pretend  # noqa: E402

CHECKPOINTS, NEAR = (
    8,
    15.0,
)  # minimap pixels: true distance that counts as at a checkpoint


class Walk(pretend.World):
    def __init__(self, seed: int, rocks_on_line: bool, legs: int = 12, leg: float = 26.0):  # fmt: skip
        super().__init__(seed, rocks=90, lakes=9)
        r = np.random.default_rng(7000 + seed)
        for _ in range(4000):
            way, p, line = r.uniform(0, 360), self.pos.copy(), [self.pos.copy()]
            for i in range(legs):
                way += r.uniform(100, 140) * r.choice([-1, 1]) if i == legs - 3 else r.uniform(-45, 45)  # fmt: skip
                p = p + leg * np.array([math.sin(math.radians(way)), -math.cos(math.radians(way))])  # fmt: skip
                line.append(p.copy())
            line = np.array(line)
            fine = np.concatenate([np.linspace(a, b, 14) for a, b in zip(line, line[1:])])  # fmt: skip
            apart = np.hypot(*(line[:, None] - line[None]).transpose(2, 0, 1))
            i, j = np.triu_indices(len(line), 4)
            dry = all(
                not self.wet(q + d)
                for q in fine[::3]
                for d in ((0, 0), (22, 0), (-22, 0), (0, 22), (0, -22))
            )
            if dry and apart[i, j].min() > 30 and fine.min() > 160 and fine.max() < pretend.SIZE - 160:  # fmt: skip
                break
        else:
            raise SystemExit(f"world {seed}: no dry line found")
        self.line, self.fine, self.path = line, fine, []
        far = lambda c, s: np.hypot(*(fine - c).T).min() > s + 4  # noqa: E731
        ends = lambda c, s: min(np.hypot(*(c - self.line[k])) for k in self.marks()) > s + 6  # noqa: E731  # fmt: skip
        if (
            rocks_on_line
        ):  # three rocks in the middle of a leg, wide enough that she must go around
            legs3 = r.choice(np.arange(1, legs - 1), 3, replace=False)
            self.rocks += [((line[k] + line[k + 1]) / 2 + r.normal(0, 1.5, 2), float(r.uniform(5, 9))) for k in legs3]  # fmt: skip
        self.rocks = [(c, s) for c, s in self.rocks if (ends(c, s) if rocks_on_line else far(c, s))]  # fmt: skip
        self.on_line = sum(not far(c, s) for c, s in self.rocks)

    def marks(self) -> list:
        return sorted({round(v) for v in np.linspace(0, len(self.line) - 1, CHECKPOINTS + 1)[1:]})  # fmt: skip

    def walk(self, way, dt):
        super().walk(way, dt)
        self.path.append(self.pos.copy())

    def score(self) -> dict:
        path, at, n = np.array(self.path), 0, 0
        for k in self.marks():
            hit = np.flatnonzero(np.hypot(*(path[at:] - self.line[k]).T) < NEAR)
            if not len(hit):
                break
            at, n = at + int(hit[0]), n + 1
        off = np.hypot(*(path[:, None, ::1][::5] - self.fine[None]).transpose(2, 0, 1)).min(1)  # fmt: skip
        return {
            "true_checkpoints": n,
            "of": len(self.marks()),
            "true_worst_off": round(float(off.max()), 1),
            "true_mean_off": round(float(off.mean()), 1),
        }


def one(seed: int, mode: str, seconds: float = 240) -> dict:
    w = Walk(seed, mode == "rocks")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "route.json"
        f.write_text(json.dumps({"points": w.line.tolist(), "checkpoints": w.marks(), "name": f"world {seed}"}))  # fmt: skip
        s = pretend.run_walking(w, Path(tmp) / "run", seconds, route=f)
    return {"world": seed, "mode": mode, "rocks_on_line": w.on_line, **w.score(), "says": s["route"]["checkpoints"], "arrived": s["route"]["arrived"],
            "minutes": s["minutes"], "recoveries": s["recoveries"] if isinstance(s.get("recoveries"), int) else len(s.get("recoveries") or []),
            "place_error_px": s.get("place_error_px"), "water_s": s["seconds_in_water"], "facing": s["facing"], "stopped": s["stopped"]}  # fmt: skip


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("clear", "rocks"))
    ap.add_argument("first", type=int)
    ap.add_argument("last", type=int)
    a = ap.parse_args()
    for seed in range(a.first, a.last):
        print(json.dumps(one(seed, a.mode)), flush=True)
