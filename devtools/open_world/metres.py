"""Read the metres under the goal marker from the picture, for the practice world's own marker (aiquest).

    python devtools/open_world/metres.py learn --display :96     (shows every number once and saves metres.png)

The whole number is compared with every number from 1 to 175: always the same letters in the same place, so no digit is cut out alone.
"""

from __future__ import annotations

import argparse
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

FILE = Path(__file__).with_name("metres.png")
HIGH, WIDE, DOWN = 14, 26, 37  # the piece of picture with the number, and how far under the marker it begins (640 wide)
MOST, SURE, CLEAR = 175, 0.72, 0.03


def yellow(rgb, x: float, y: float):
    """How much each pixel looks like the yellow letters; None at the edge of the picture. Tried one pixel to each side."""
    i, k = int(round(y)) + DOWN, int(round(x)) - WIDE // 2
    if i < 0 or k < 1 or i + HIGH > rgb.shape[0] or k + WIDE + 1 > rgb.shape[1]:
        return None
    p = rgb[i : i + HIGH, k - 1 : k + WIDE + 1].astype(np.float32)
    return np.clip(np.minimum(p[..., 0], p[..., 1]) - p[..., 2], 0, 130)


class Metres:
    def __init__(self, file=FILE):
        import cv2

        t = cv2.imread(str(file), cv2.IMREAD_GRAYSCALE).astype(np.float32)
        self.t = self._flat(t.reshape(-1, HIGH, WIDE))

    @staticmethod
    def _flat(a):
        a = a.reshape(len(a), -1)
        a = a - a.mean(1, keepdims=True)
        return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-6)

    def read(self, rgb, marker):
        """Metres, or None when the letters cannot be told apart from what is behind them."""
        s = None if marker is None else yellow(rgb, *marker)
        if s is None:
            return None
        c = np.max([self.t @ self._flat(s[None, :, d : d + WIDE])[0] for d in (0, 1, 2)], 0)  # fmt: skip
        a, b = np.argsort(c)[::-1][:2]
        return int(a) + 1 if c[a] >= SURE and (c[a] - c[b] >= CLEAR or abs(a - b) == 1) else None  # fmt: skip


def learn(display: str) -> None:
    import cv2
    from walk import find_marker
    from world import World

    with tempfile.TemporaryDirectory(prefix="metres-") as tmp, World(tmp, 23001, third=False, display=display, port=30000 + int(display[1:])) as g:  # fmt: skip
        g.cmd("survey", timeout=90, x=0, z=0, r=40, spots=1)
        time.sleep(3)  # she lands
        up, out = 1.625, []
        for n in range(1, MOST + 1):
            seen = []
            for yaw in (0.0, 1.9):
                g.cmd("look", yaw=yaw, pitch=-0.5)
                # exactly n metres from the eye, a little above the middle of the picture
                a, h = n * math.cos(0.6), n * math.sin(0.6)
                e = g.quest("where")
                g.quest("goal", x=e["x"] - a * math.sin(yaw), y=e["y"] + up + h - 2.5, z=e["z"] + a * math.cos(yaw), r=0.1)  # fmt: skip
                time.sleep(0.12)
                for _ in range(12):
                    pic = g.shot()
                    m = find_marker(pic)
                    s = m and yellow(pic, *m)
                    if s is not None and m:
                        seen.append(s[:, 1:-1])
                        break
                    time.sleep(0.05)
            if not seen:
                raise SystemExit(f"marker not seen at {n} m")
            out.append(np.median(seen, 0))
        cv2.imwrite(str(FILE), np.concatenate(out).round().astype(np.uint8))
        print({"numbers": len(out), "file": str(FILE)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["learn"])
    ap.add_argument("--display", default=":96")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    learn(ap.parse_args().display)
