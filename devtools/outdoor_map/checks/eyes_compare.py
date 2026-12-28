"""Do eyes that see closed ways help? The explorer in rocky pretend worlds, 2 pretend minutes each (about 20 s of real time):

    python devtools/outdoor_map/checks/eyes_compare.py none|measured|slow|perfect|rocks FIRST END [ROCKS]

measured: as good as genshin_way_eyes.pt in its test (2026-12-28): sees 77 % of the closed ways, calls 4 % of the open ones closed.
slow: the same, and every answer takes 0.128 s, as on the PC with 24 threads. The rocks are not on the small map, as in the game.
rocks: calls every way closed in half of the places, as in the live run of 2026-12-28 at Windrise (closed share 0.48).
A wrong answer stays wrong for the same place and way (a picture that fools the eyes once fools them again), so looking twice is no help.
"""

import json
import math
import pathlib
import sys
import tempfile
import types

import numpy as np

R = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R.parent / "pc_control")]
import pretend  # noqa: E402

FOUND, FALSE = 0.773, 0.041
REACH = 6.0  # map pixels ahead that count as "this way"


class Eyes:
    checked = True

    def __init__(self, w, mode):
        self.w, self.mode, self.right = w, mode, [0, 0, 0, 0]

    def closed(self, deg):
        a = math.radians(deg)
        step = np.array([math.sin(a), -math.cos(a)])
        return any(not self.w.free(self.w.pos + step * d) for d in np.arange(1.0, REACH + 0.1, 1.0))  # fmt: skip

    def advice(self, _full):
        w, ways = self.w, {}
        if self.mode == "slow":
            w.t += 0.128
        for side in (-45, 0, 45):
            deg = w.cam + side
            real = self.closed(deg)
            key = [int(v) for v in (w.pos[0] // 6, w.pos[1] // 6, (deg % 360) // 45)]
            dice = np.random.default_rng([7, *key]).random()
            if self.mode == "rocks":  # a whole place looks closed, whichever way
                bad = np.random.default_rng([9, key[0] // 5, key[1] // 5]).random() < 0.45
                real = real or bad
            says = real if self.mode == "perfect" else dice < (FOUND if real else FALSE)
            self.right[2 * real + says] += 1
            ways[side] = {"closed": float(says), "says_closed": bool(says)}
        return {"ways": ways}


def main(mode: str, first: str, end: str, rocks: str = "350") -> None:
    for seed in range(int(first), int(end)):
        w = pretend.World(seed, rocks=int(rocks))
        eyes = None if mode == "none" else Eyes(w, mode)
        run, keep = pretend.run_walking, types.SimpleNamespace
        # run_walking makes its own arguments: hand the eyes over there
        pretend.types = types.SimpleNamespace(SimpleNamespace=lambda **k: keep(**k, **({"way_eyes": eyes} if "exe" in k and eyes else {})))  # fmt: skip
        with tempfile.TemporaryDirectory() as d:
            s = run(w, pathlib.Path(d), 120)
        pretend.types = types
        print(json.dumps({"mode": mode, "world": seed, "rocks": int(rocks), "new": s["new_squares"], "recoveries": s.get("recoveries"), "walked": s.get("walked_px"), "stopped": s["stopped"][:40], "answers": eyes.right if eyes else None, "eyes": s.get("way_eyes")}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
