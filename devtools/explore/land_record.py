"""Pictures of places in Luanti's open landscape, with labels (docs/explore-engine.md, landscape step 1).

Places stand on a 6 m grid that can be walked from the start. At each place: four views, seen a few times from slightly
different spots. The labels (which way is open, how far) come from the game's height map and are for training only.
Same files as maze_record.py, so maze_eyes.py trains and checks on them unchanged.

    python devtools/explore/land_record.py --seeds 41001-41060 --out .dev-data/explore/land/train
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "luanti_wood"))
from maze import STEP  # noqa: E402

PITCH, FAR, R = 6, 12, 60
SETTLE = 0.12
DOWN = 0.3  # the player looks 17 degrees down: the ground from about 1 m on and the horizon are both in the picture
EDGE = (
    FAR + 3
)  # places stay this far inside the known height map: where it ends, nobody knows what is open


def walkable(h, x: int, z: int, way: int, far: int = FAR) -> int:
    """Metres that can be walked straight ahead over the height map h[z, x] (below 1: water, tree or unknown)."""
    dx, dz = STEP[way]
    n = 0
    while n < far:
        a, b = z + dz * (n + 1), x + dx * (n + 1)
        if not (0 <= a < h.shape[0] and 0 <= b < h.shape[1]) or h[a, b] < 1:
            break
        if not -3 <= h[a, b] - h[a - dz, b - dx] <= 1:
            break
        n += 1
    return n


def ahead(h, x: float, z: float, yaw: float, far: int = FAR) -> float:
    """The same from where the player really stands (map metres) and really looks: the label must fit the picture."""
    dx, dz = -math.sin(yaw), math.cos(yaw)
    here = (round(z), round(x))
    for k in range(1, far * 10 + 1):
        a = (round(z + dz * k / 10), round(x + dx * k / 10))
        if a == here:
            continue
        if not (0 <= a[0] < h.shape[0] and 0 <= a[1] < h.shape[1]) or h[a] < 1:
            return (k - 1) / 10
        if not -3 <= h[a] - h[here] <= 1:
            return (k - 1) / 10
        here = a
    return float(far)


def grid(h, start, most: int = 48) -> list:
    """Places (x, z) that can be reached from the start in straight pieces of one grid step, nearest first."""
    todo, seen = [start], {start}
    for x, z in todo:
        for way, (dx, dz) in enumerate(STEP):
            q = (x + PITCH * dx, z + PITCH * dz)
            if min(q) < EDGE or q[0] >= h.shape[1] - EDGE or q[1] >= h.shape[0] - EDGE:
                continue
            if q not in seen and walkable(h, x, z, way, PITCH) == PITCH:
                seen.add(q)
                todo.append(q)
        if len(todo) >= most:
            break
    return todo[:most]


def region(g, seed: int):
    """A piece of land with room to explore: height map, places, and the map's corner in the world."""
    rnd = random.Random(seed)
    for _ in range(12):
        cx, cz = rnd.randrange(-900, 900), rnd.randrange(-900, 900)
        s = g.cmd("surface", x=cx, z=cz, r=R, y0=-4, y1=76, timeout=150)
        h = np.array(s["heights"], int).reshape(2 * R + 1, 2 * R + 1)
        h[h >= 75] = -1
        good = np.argwhere((h >= 1) & (h <= 70))
        good = good[((good >= EDGE) & (good <= 2 * R - EDGE)).all(1)]
        if len(good) < 2000:
            continue
        for _ in range(8):
            z, x = good[rnd.randrange(len(good))]
            places = grid(h, (int(x), int(z)))
            if len(places) >= 30:
                return h, places, (cx - R, cz - R)
    return None


def one(g, seed: int, takes: int, size) -> dict:
    from maze_world import YAW
    from PIL import Image

    found = region(g, seed)
    if found is None:
        return {}
    h, places, (ox, oz) = found
    rnd = np.random.default_rng(seed)
    seen: list = [[] for _ in places]
    x, z = places[0]
    g.cmd("place", x=ox + x, z=oz + z, yaw=0.0, pitch=DOWN)
    time.sleep(5)  # the land around the first place still loads
    # Every place once, then all of them again: between two visits the clouds move on and the light changes. Two visits
    # in a row would show the same clouds, and the network would learn the sky instead of the place.
    for _ in range(takes):
        for i, (x, z) in enumerate(places):
            for _try in range(6):
                sx, sz = rnd.uniform(-1.0, 1.0, 2)
                spot = {"x": ox + x + sx, "z": oz + z + sz, "pitch": DOWN}
                if h[round(z + sz), round(x + sx)] < 1:
                    continue  # in water or in a tree: not a place to stand
                if g.cmd("place", yaw=YAW[0], **spot).get("ok"):
                    break
            else:
                continue
            g.cmd("time", tod=float(rnd.uniform(0.32, 0.68)))
            for way in range(4):
                turn = math.radians(rnd.uniform(-10, 10))
                g.cmd("place", yaw=YAW[way] + turn, **spot)
                time.sleep(SETTLE)
                pic = Image.fromarray(g.shot()).resize(size, Image.BILINEAR)
                far = ahead(h, x + sx, z + sz, YAW[way] + turn)
                seen[i].append((np.asarray(pic), (x, z), way, far >= PITCH, max(far, 0.2), (sx, sz, turn)))  # fmt: skip
    out: dict = {k: [] for k in ("pics", "cell", "way", "open", "ahead", "off")}
    for rows in seen:
        if len(rows) == takes * 4:  # only complete places
            for r in rows:
                for k, v in zip(out, r):
                    out[k].append(v)
    return {k: np.asarray(v) for k, v in out.items()}


def main(argv=None) -> int:
    from game import Game
    from maze_record import SIZE

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--takes", type=int, default=2)
    ap.add_argument("--display", default=":95")
    a = ap.parse_args(argv)
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    if hi >= 43000:
        raise SystemExit("43xxx and 47xxx are for practice and the final: not recorded")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for s in range(lo, hi + 1):
        if (out / f"{s}.npz").exists():
            continue
        t = time.time()
        with tempfile.TemporaryDirectory(prefix="explore-land-") as tmp:
            with Game(tmp, s, display=a.display, port=30000 + int(a.display[1:])) as g:
                d = one(g, s, a.takes, SIZE)
        if d and len(d["pics"]):
            part = out / f"{s}.part.npz"
            np.savez_compressed(part, **d)
            part.rename(out / f"{s}.npz")
        print(json.dumps({"world": s, "pictures": len(d.get("pics", ())), "seconds": round(time.time() - t)}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
