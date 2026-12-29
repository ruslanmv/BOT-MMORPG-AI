"""Labelled pictures for the explore engine's eyes: every cell of many mazes, all four ways, a little off centre (dev only).

    python devtools/explore/maze_record.py --seeds 31001-31060 --out .dev-data/explore/train --display :94

One npz per maze: pics (N, 90, 160, 3), cell (N, 2), way (N) 0-3 = east, west, north, south, open (N) = corridor ahead,
ahead (N) = metres to the wall ahead, off (N, 3) = side steps and turn. Labels come from the layout and are used for training and scoring only. Never the final's
mazes. Finished mazes are kept: the same command goes on after a stop.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from maze import STEP, Maze  # noqa: E402

SIZE = (160, 90)
SETTLE = 0.16  # seconds until the game shows the new view


def ahead(maze: Maze, walls: set, x: float, z: float, way: int) -> float:
    """Metres (blocks) from (x, z) to the first wall block straight ahead along the compass way."""
    dx, dz = STEP[way]
    d = 0.0
    while (
        d < 60
        and (math.floor(x + dx * d + 0.5), math.floor(z + dz * d + 0.5)) not in walls
    ):
        d += 0.05
    return d


def one(w, maze: Maze, takes: int, wide: float) -> dict:
    from PIL import Image

    rnd, out = (
        np.random.default_rng(maze.seed),
        {k: [] for k in ("pics", "cell", "way", "open", "ahead", "off")},
    )
    walls = {(x, z) for x, z, _t in maze.blocks()}
    for c in maze.cells():
        opened = maze.open(c)
        for _ in range(takes):
            sx, sz = rnd.uniform(-wide, wide, 2)
            for way, (dx, dz) in enumerate(STEP):
                turn = math.radians(rnd.uniform(-12, 12))
                w.put(c, way, turn, (sx, sz))
                time.sleep(SETTLE)
                out["pics"].append(
                    np.asarray(Image.fromarray(w.shot()).resize(SIZE, Image.BILINEAR))
                )
                x, z = maze.centre(c)
                out["cell"].append(c)
                out["way"].append(way)
                out["open"].append((c[0] + dx, c[1] + dz) in opened)
                out["ahead"].append(ahead(maze, walls, x + sx, z + sz, way))
                out["off"].append((sx, sz, turn))
    return {k: np.asarray(v) for k, v in out.items()}


def main(argv=None) -> int:
    from maze_world import MazeWorld

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--takes", type=int, default=2)
    ap.add_argument(
        "--wide",
        type=float,
        default=0.68,
        help="metres off the middle, up to touching the wall (0.7)",
    )
    ap.add_argument("--display", default=":94")
    a = ap.parse_args(argv)
    lo, hi = map(int, a.seeds.split("-"))
    if hi >= 37000:
        raise SystemExit("37xxx are the final's mazes: never recorded")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    todo = [s for s in range(lo, hi + 1) if not (out / f"{s}.npz").exists()]
    if not todo:
        return 0
    with tempfile.TemporaryDirectory(prefix="explore-") as tmp:
        with MazeWorld(
            tmp, Maze(todo[0]), display=a.display, port=30000 + int(a.display[1:])
        ) as w:
            for s in todo:
                t, maze = time.time(), Maze(s)
                w.build(maze)
                time.sleep(1.5)
                d = one(w, maze, a.takes, a.wide)
                part = out / f"{s}.part.npz"
                np.savez_compressed(part, **d)
                part.rename(out / f"{s}.npz")
                print(
                    json.dumps(
                        {
                            "maze": s,
                            "pictures": len(d["pics"]),
                            "seconds": round(time.time() - t),
                        }
                    ),
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
