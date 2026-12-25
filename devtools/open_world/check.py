"""M0: does the practice world run well enough to play from the picture? Prints pictures per second and saves shots.

python devtools/open_world/check.py --out DIR [--seed 101] [--size 640x360]
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from world import World  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--seed", type=int, default=101)
ap.add_argument("--size", default="640x360")
ap.add_argument("--view", type=int, default=100)
ap.add_argument("--display", default=":96")
a = ap.parse_args()
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
from PIL import Image  # noqa: E402

size = tuple(int(v) for v in a.size.split("x"))
with World(out, a.seed, size=size, view_range=a.view, display=a.display) as g:
    s = g.cmd("survey", timeout=90, x=0, z=0, r=100, spots=40)
    spots = [p for p in s["spots"] if p[1] > 2]
    x, y, z, _ = spots[0]
    far = max(spots, key=lambda p: -abs(np.hypot(p[0] - x, p[2] - z) - 90))
    yaw = float(np.arctan2(-(far[0] - x), far[2] - z))
    g.cmd("place", x=x, y=y + 0.51, z=z, yaw=yaw, pitch=0.1)
    d = g.quest("goal", x=far[0], y=far[1], z=far[2])
    time.sleep(6)
    Image.fromarray(g.shot()).save(out / "start.png")
    before = g.quest("where")
    g.key_down("w")
    t0, last, new, grabs = time.time(), None, 0, 0
    while time.time() - t0 < 12:
        im = g.shot()[::4, ::4].copy()
        grabs += 1
        if last is None or (im != last).mean() > 0.01:
            new += 1
        last = im
        g.mouse(3 if int(time.time() - t0) % 2 else -3, 0)
        time.sleep(0.004)
    g.key_up("w")
    after = g.quest("where")
    Image.fromarray(g.shot()).save(out / "walk.png")
    print(json.dumps({"size": a.size, "new_pictures_per_s": round(new / 12, 1), "grabs_per_s": round(grabs / 12, 1),
                      "goal_m": round(d["dist"], 1), "walked_m": round(before["dist"] - after["dist"], 1)}))  # fmt: skip
