"""Forward or still camera in the pretend worlds, 2 pretend minutes each (about 20 s of real time a world):

    python devtools/outdoor_map/checks/camera_compare.py forward|still|hi|lo|old FIRST END

hi and lo: the camera turns 1.6 or 0.6 times as much as measured. old: a helper that cannot turn while walking.
"""

import json
import pathlib
import sys
import tempfile
import types

import numpy as np

R = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R.parent / "pc_control")]
import drive_explore  # noqa: E402
import pretend  # noqa: E402

FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)


def main(mode: str, first: str, end: str) -> None:
    for seed in range(int(first), int(end)):
        w = pretend.World(seed)
        w.gain, w.can_turn = {"hi": 1.6, "lo": 0.6}.get(mode, 1.0), mode != "old"
        cal = types.SimpleNamespace(
            crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None
        )
        out = pathlib.Path(tempfile.mkdtemp())
        a = types.SimpleNamespace(
            memory=None, seconds=120, out=out, still_camera=mode == "still"
        )
        s = drive_explore.run(a, cal, w.send, pretend.Stream(w, 0.1), clock=lambda: w.t,
                              sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
        keep = ("stopped", "new_squares_per_minute", "recoveries", "camera")
        row = {k: s.get(k) for k in keep}
        print(json.dumps({"mode": mode, "world": seed, **row}), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4]) if len(sys.argv) == 4 else sys.exit(__doc__)
