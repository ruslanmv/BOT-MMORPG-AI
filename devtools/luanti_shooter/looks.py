"""Play like play.py, and also save every single look (small picture, distances, keys) to test the sense of movement offline (dev only).

python devtools/luanti_shooter/looks.py LOOKS.npz --player ai --weights ... --map village --seeds 392 --seconds 45 --out DIR
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import play
import player


def main() -> int:
    out, log = sys.argv.pop(1), []
    real = player.Shooter.step

    def step(self, rgb, t):
        r = real(self, rgb, t)
        if self.last_view and r["mode"] not in ("down", "wait", "ready"):
            small = cv2.cvtColor(
                cv2.resize(rgb, (160, 90), interpolation=cv2.INTER_AREA),
                cv2.COLOR_RGB2GRAY,
            )
            keys = [k in r["keys"] for k in "wasd"]
            log.append(
                (
                    t,
                    r["yaw"],
                    r["pitch"],
                    *r["at"],
                    keys,
                    small,
                    self.last_view[2].astype(np.float16),
                    self.last_view[1].argmax(0).astype(np.uint8),
                )
            )
        return r

    player.Shooter.step = step
    code = play.main()
    names = ("t", "yaw", "pitch", "x", "z", "keys", "small", "far", "kinds")
    np.savez_compressed(
        out, **{n: np.array([q[i] for q in log]) for i, n in enumerate(names)}
    )
    return code or 0


if __name__ == "__main__":
    raise SystemExit(main())
