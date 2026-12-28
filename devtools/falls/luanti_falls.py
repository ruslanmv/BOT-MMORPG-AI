"""Walks with real falls in Luanti, seen from behind her, with the true height at every picture: to build and test the fall finder (dev only, no Genshin).

    python devtools/falls/luanti_falls.py --seeds 67001-67010 --out <folder> --display :86

Half of the walks start in front of a drop and go over it, half are ordinary walks with turns, looks up and down, steps and jumps. One file a walk: pictures (160 x 90, grey), time, height.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import threading
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "edge_eyes"), str(HERE.parent / "luanti_wood")]
import luanti_edges as e  # noqa: E402

SECONDS, HZ = 6.0, 30


def walk(g, dice, seconds: float = SECONDS) -> tuple:
    """Hold W, now and then turn or look up or down like a player's mouse. Returns times, grey pictures (30 a second), heights at those times."""
    t, pics, clock, high, start, next_move, left = [], [], [], [], time.time(), 0.6, (0, 0, 0)  # fmt: skip
    on = threading.Event()

    def heights():
        while not on.is_set():
            a = time.time()
            y = g.cmd("state")["y"]
            clock.append((a + time.time()) / 2 - start)
            high.append(y)

    side = threading.Thread(target=heights)
    side.start()
    g.key_down("w")
    try:
        while (now := time.time() - start) < seconds:
            if now > next_move:
                n = int(dice.integers(9, 27))
                left = (n, int(dice.normal(0, 9)), int(dice.normal(0, 3)))
                next_move = now + float(dice.uniform(0.7, 2.2))
            if left[0]:
                g.mouse(left[1], left[2])
                left = (left[0] - 1, *left[1:])
            t.append(time.time() - start)
            pics.append(cv2.resize(cv2.cvtColor(g.shot(), cv2.COLOR_RGB2GRAY), (160, 90), interpolation=cv2.INTER_AREA))  # fmt: skip
            time.sleep(max(0.0, 1 / HZ - (time.time() - start - now)))
    finally:
        g.key_up("w")
        on.set()
        side.join()
    return np.array(t, np.float32), np.array(pics), np.interp(t, clock, high).astype(np.float32)  # fmt: skip


def main() -> None:
    from game import Game

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default=":86")
    ap.add_argument("--walks", type=int, default=16)
    a = ap.parse_args()
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    for seed in range(lo, hi + 1):
        out = Path(a.out) / f"{seed}.npz"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        begin, dice, kept = time.time(), np.random.default_rng(seed), {}
        with tempfile.TemporaryDirectory(prefix="falls-") as tmp:
            with Game(tmp, seed, display=a.display, port=30000 + int(a.display[1:])) as g:  # fmt: skip
                g.cmd("hold", item="")
                for _ in range(14):
                    cx, cz = (int(v) for v in dice.integers(-900, 900, 2))
                    h = np.array(g.cmd("surface", x=cx, z=cz, r=e.R, timeout=150)["heights"], float).reshape(2 * e.R + 1, -1)  # fmt: skip
                    water = h == -1004
                    high = np.where(h < -900, np.nan, h)
                    land = np.where(water, 0.0, high)
                    if e.steep(land) >= 40:
                        break
                views = [v for v in e.views(land, dice, 60) if not water[v[1], v[0]]]
                over = [v for v in views if v[3][1][0] == "edge" and v[3][1][1] <= 5]
                plain = [v for v in views if v[3][1][0] == "open"]
                todo = over[: a.walks // 2] + plain[: a.walks - min(len(over), a.walks // 2)]  # fmt: skip
                behind = False
                for x, z, yaw, _, down in todo:
                    if not g.cmd("place", x=cx - e.R + x, y=float(high[z, x]) + 0.51, z=cz - e.R + z, yaw=yaw, pitch=down)["ok"]:  # fmt: skip
                        continue
                    time.sleep(1.0 if behind else 2.0)
                    if not behind:
                        g.focus()
                        g.tap("c")
                        time.sleep(0.5)
                        behind = True
                    t, pics, y = walk(g, dice)
                    k = len(kept) // 3
                    kept |= {f"t{k}": t, f"pics{k}": pics, f"y{k}": y}
        np.savez_compressed(out, **kept)
        falls = [float(kept[f"y{k}"].max() - kept[f"y{k}"].min()) for k in range(len(kept) // 3)]  # fmt: skip
        rate = [len(kept[f"t{k}"]) / SECONDS for k in range(len(kept) // 3)]
        print(json.dumps({"world": seed, "walks": len(falls), "with 5 m between highest and lowest": sum(f >= 5 for f in falls), "pictures a second": round(float(np.mean(rate)), 1) if rate else math.nan, "seconds": round(time.time() - begin)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
