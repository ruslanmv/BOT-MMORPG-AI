"""One clear picture for the video: a friend (blue sleeves) next to an enemy (red sleeves). Staged with the game's own soldiers (dev only).

python devtools/luanti_shooter/pair.py OUT_DIR [--map littletown] [--n 6]
"""

from __future__ import annotations

import argparse
import math
import random
import time
from pathlib import Path

import cv2
from game import Game
from record import wait_map


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--map", default="littletown")
    ap.add_argument("--n", type=int, default=6)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with Game(
        out / "work",
        1,
        map_name=a.map,
        display=":155",
        port=31655,
        size=(1920, 1080),
        quality="film",
        extra={"arena_safe": "true"},
    ) as g:
        wait_map(g)
        time.sleep(3)
        g.cmd("nobots")
        g.cmd("time", tod=0.5)
        spots, rnd, n = g.cmd("spots", seed=3, n=250)["spots"], random.Random(5), 0
        level = {}
        for x, y, z in spots:
            level.setdefault(round(y), []).append((x, y, z))
        ground = max(level.values(), key=len)  # the open ground
        while n < a.n:
            x, y, z = rnd.choice(ground)
            yaw = rnd.uniform(0, 2 * math.pi)
            fx, fz = -math.sin(yaw), math.cos(yaw)  # where the camera looks
            rx, rz = math.cos(yaw), math.sin(yaw)
            who = [{"x": x + fx * 2.6 + rx * s * 0.75, "y": y, "z": z + fz * 2.6 + rz * s * 0.75, "team": t, "yaw": yaw + math.pi - s * 0.35, "pose": "stand", "phase": 0.2,
                    "gun": 2} for s, t in ((-1, "blue"), (1, "red"))]  # fmt: skip
            g.cmd("stage", people=who)
            g.cmd("look", x=x, y=y, z=z, yaw=yaw, pitch=0.12)
            time.sleep(1.5)
            lab = g.cmd("label", cols=0, rows=0)["people"]
            if len(lab) == 2 and min(q[4] for q in lab) > 0.95:
                cv2.imwrite(str(out / f"pair-{n}.png"), g.shot()[..., ::-1])
                n += 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
