"""Record the engine's experience in practice lands with climbing slopes (rocky/climb_land.py). No game. Lands: see README.md.

python devtools/nav_data/practice_record.py FIRST END .dev-data/nav_data/practice [--eyes see80x5]      # END is not included; one line of counts a land"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import types
from pathlib import Path
from unittest import mock

import cv2

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "rocky"), str(HERE.parent / "outdoor_map")]
import climb_land  # noqa: E402
from experience import Experience  # noqa: E402

FOR_TEST = range(1901, 2001)  # one test of version 1; never recorded for training


def walk(seed: int, out=None, eyes: str = "", seconds=None) -> dict:
    """One walk. ``out``: keep the experience there. ``steps``: the engine's own notes, to compare a recorded walk with one that is not."""
    if out and seed in FOR_TEST:
        raise ValueError(f"land {seed} is kept for the test")
    d, w, e = climb_land.explorer("today"), climb_land.Climb(seed), climb_land.EYES.get(eyes)  # fmt: skip
    if eyes and e is None:
        raise ValueError(f"no such eyes: {eyes}")
    cal = types.SimpleNamespace(crop=w.crop, boxes=lambda _f: {"health": climb_land.bench.FULL}, layout=None)  # fmt: skip
    quick = (mock.patch.object(d.live.healthbar, "find", lambda *_a, **_k: []), mock.patch.object(d.detect, "f_prompt", lambda *_a, **_k: None))  # fmt: skip
    diary = Experience(Path(out) / f"land-{seed}") if out else None
    told = climb_land.Told(w, *e[:2], (-45, 0, 45)) if e else None
    with tempfile.TemporaryDirectory() as tmp, quick[0], quick[1], mock.patch.object(d.ex, "DOUBT", e[2] if e else d.ex.DOUBT):  # fmt: skip
        a = types.SimpleNamespace(memory=None, seconds=seconds or climb_land.SECONDS, out=Path(tmp), leave_corners=True, paths=True, room=1, way_eyes=told, experience=diary)  # fmt: skip
        t0 = time.perf_counter()
        s = d.run(a, cal, w.send, climb_land.bench.Pictures(w, 0.15), clock=lambda: w.t, sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
        real, steps = time.perf_counter() - t0, (Path(tmp) / "steps.jsonl").read_text()
    say = {"land": seed, "recoveries": s.get("climbs", 0), "new": s.get("new_squares_this_run") or 0, "stopped": s.get("stopped"), "computed_s": round(real, 1)}  # fmt: skip
    return say | ({"experience": diary.close()} if diary else {}) | {"steps": steps}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("out")
    ap.add_argument("--eyes", default="")
    a = ap.parse_args()
    cv2.setNumThreads(1)
    for n in range(a.first, a.end):
        r = walk(n, a.out, a.eyes)
        del r["steps"]
        print(json.dumps(r), flush=True)
