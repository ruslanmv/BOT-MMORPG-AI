"""Is the way straight ahead of the camera closed? Advice for the walking explorer, nothing more. CPU only.

    eyes = Advice("way_eyes.pt")          # once
    eyes.advice(full_bgr)                 # {"closed": 0..1, "says_closed": bool}, or None when the picture is not usable

    python devtools/outdoor_obstacles/advice.py --weights way_eyes.pt [--cores 1]      # milliseconds per picture on this computer

Use it to prefer another way of similar worth. Never to forbid one, never in place of the stuck, water, wall and health checks: it misses one closed way in four (RULE.md).
The present weights learned from Luanti. Off in Genshin until a test with the PC's own pictures has passed.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tries import SIZE  # noqa: E402
from way_eyes import WAYS, load, together  # noqa: E402

AHEAD = WAYS.index(0)
FLAT = 4.0  # a loading screen, a black or a one-coloured picture says nothing


class Advice:
    def __init__(self, weights):
        self.models, self.limit, _ = load(weights)
        self.wide = max(m.wide for m in self.models)

    def advice(self, full):
        ok = isinstance(full, np.ndarray) and full.dtype == np.uint8 and full.ndim == 3 and full.shape[2] == 3  # fmt: skip
        if not ok or full.shape[1] < SIZE[0] or abs(full.shape[1] / full.shape[0] - 16 / 9) > 0.06:  # fmt: skip
            return None
        # the same two steps as the pictures it learned from
        im = cv2.resize(full, SIZE, interpolation=cv2.INTER_AREA)
        im = cv2.resize(im, (self.wide, self.wide * 9 // 16), interpolation=cv2.INTER_AREA)  # fmt: skip
        if im.std() < FLAT:
            return None
        x = torch.from_numpy(im[..., ::-1].transpose(2, 0, 1).copy())[None]
        p = float(together(self.models, x, torch.tensor([AHEAD]))[0])
        return {"closed": round(p, 3), "says_closed": p > self.limit}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--weights", required=True)
    ap.add_argument("--cores", type=int, default=0)
    a = ap.parse_args()
    if a.cores:
        torch.set_num_threads(a.cores)
        cv2.setNumThreads(a.cores)
    eyes = Advice(a.weights)
    full = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), np.uint8)
    ms = []
    for _ in range(45):
        t = time.perf_counter()
        eyes.advice(full)
        ms.append((time.perf_counter() - t) * 1000)
    ms = sorted(ms[5:])
    print({"cores": torch.get_num_threads(), "ms_middle": round(ms[20], 1), "ms_slowest": round(ms[-1], 1)})  # fmt: skip


if __name__ == "__main__":
    main()
