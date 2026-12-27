import json
import math
import pathlib
import sys
import tempfile
import types
import shutil
import traceback
import numpy as np

R = pathlib.Path(__file__).resolve().parents[2] / "devtools" / "outdoor_map"
sys.path[:0] = [str(R), str(R.parent / "pc_control")]
import drive_explore
import pretend

FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)


class W(pretend.World):
    a = b = 0.0

    def walk(self, way, dt):
        if abs((math.degrees(way) - self.cam + 180) % 360 - 180) <= 30:
            self.a += dt
        else:
            self.b += dt
        return super().walk(way, dt)


for seed in map(int, sys.argv[2:]):
    w = W(seed)
    cal = types.SimpleNamespace(
        crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None
    )
    out = pathlib.Path(tempfile.mkdtemp(prefix="cam-"))
    try:
        s = drive_explore.run(
            types.SimpleNamespace(
                memory=None, seconds=120, out=out, still_camera=sys.argv[1] == "old"
            ),
            cal,
            w.send,
            pretend.Stream(w, 0.1),
            clock=lambda: w.t,
            sleep=lambda x: setattr(w, "t", w.t + x),
        )
        f = out / "steps.jsonl"
        last = json.loads(f.read_text().splitlines()[-1]) if f.exists() else None
        true = min(w.seen, key=lambda v: abs(v[0] - last["t"]))[1] if last else None
        err = (
            None
            if last is None
            else round(float(np.hypot(*(np.array(last["at"]) - (true - w.start)))), 1)
        )
        r = {
            "stopped": s.get("stopped"),
            "squares_a_minute": s.get("new_squares_per_minute"),
            "new_squares": s.get("new_squares"),
            "recoveries": s.get("recoveries"),
            "place_error": err,
        }
    except Exception as e:
        r = {
            "stopped": "crash: " + repr(e)[:120],
            "trace": traceback.format_exc()[-300:],
        }
    print(
        json.dumps(
            {
                "camera": sys.argv[1],
                "area": seed,
                **r,
                "walked_s": round(w.a + w.b, 1),
                "facing": round(w.a / max(0.1, w.a + w.b), 3),
                "water_s": round(w.swam / 10, 1),
            }
        ),
        flush=True,
    )
    shutil.rmtree(out)
