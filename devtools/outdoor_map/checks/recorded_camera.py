"""Check the small map reading on this PC's own recordings; prints numbers only, no picture leaves the PC.

    python devtools/outdoor_map/checks/recorded_camera.py CALIBRATION.json FOLDER_WITH_PICTURES [EVERY]

The pictures must be in time order by name. For every pair of pictures at most 8 steps apart it asks: is the same place known again,
with normal and with faint marks, and how long does it take? A match more than 40 pixels away counts as far (walking: wrong).
And for the camera: how often one reading jumps more than 60 degrees from the one before, and what memory.View makes of it.
"""

import json
import pathlib
import sys
import time

import cv2
import numpy as np

R = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R.parent / "pc_control")]
import calibrate  # noqa: E402
import explore_live as ex  # noqa: E402
import memory  # noqa: E402
import register as rg  # noqa: E402


def compare(crops: list) -> dict:
    out = {"pictures": len(crops)}
    for faint in (False, True):
        t = time.perf_counter()
        looks = [rg.look(c, faint=faint) for c in crops]
        ms = (time.perf_counter() - t) * 1000 / max(1, len(crops))
        known = far = pairs = 0
        for i, a in enumerate(looks):
            for b in looks[i + 1 : i + 9]:
                if a.des is None or b.des is None:
                    continue
                p = rg.match(b, a.xy, a.des)
                pairs += 1
                known += p is not None
                far += p is not None and float(np.hypot(*p.at)) > 40
        out["faint" if faint else "normal"] = {"marks": round(float(np.mean([len(x.xy) for x in looks]))), "pairs": pairs, "known": known, "far": far, "ms": round(ms, 1)}  # fmt: skip
    view, plain, followed, apart = memory.View(), [], [], 0
    for c in crops:
        s = ex.heading_scores(c)
        plain.append(int(np.argmax(s)) * 3)
        followed.append(view.see(s))
        apart += abs((plain[-1] - followed[-1] + 180) % 360 - 180) > 60
    jumps = lambda x: int((np.abs((np.diff(x) + 180) % 360 - 180) > 60).sum())  # noqa: E731
    out["camera"] = {"jumps_plain": jumps(plain), "jumps_followed": jumps(followed), "apart_over_60": apart}  # fmt: skip
    return out


def main(cal: str, folder: str, every: str = "1") -> None:
    c = calibrate.Calibration.load(cal)
    files = sorted(f for f in pathlib.Path(folder).iterdir() if f.suffix.lower() in (".png", ".jpg"))  # fmt: skip
    pictures = (cv2.imread(str(f)) for f in files[:: int(every)][:400])
    print(json.dumps(compare([c.crop(p) for p in pictures if p is not None])))


if __name__ == "__main__":
    main(*sys.argv[1:])
