"""The pretend land with what makes the view cone on the small map hard to read: bright and dark patches of ground, a map that lets the scene shine
through, a weak cone at night. Made up: nobody of the Studio has seen the real map; the strength is chosen so that the explorer disbelieves as
many readings as in the PC's live runs (26 to 240 in 5 minutes)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
import pretend  # noqa: E402

yy, xx = np.mgrid[-96:96, -96:96] + 0.5
RADIUS = np.hypot(xx, yy)
ANGLE = np.degrees(np.arctan2(xx, -yy))


def soft(r, cells: int, size: int) -> np.ndarray:
    return cv2.resize(r.normal(0, 1, (cells, cells)).astype(np.float32), (size, size), interpolation=cv2.INTER_CUBIC)  # fmt: skip


class Patchy(pretend.World):
    """``patch``: how much brighter or darker the ground gets (0.2: by a fifth); ``cone``: how much the cone brightens; ``shine``: grey levels of the scene behind the map."""

    def __init__(self, seed: int, patch: float = 0.2, cone: float = 1.25, shine: float = 6.0, **k):  # fmt: skip
        super().__init__(seed, **k)
        r = np.random.default_rng(seed + 30_000_000)
        n = pretend.SIZE
        field = 0.7 * soft(r, n // 45, n) + 0.5 * soft(r, n // 110, n)
        self.im = np.clip(self.im * np.exp(patch * field)[..., None], 0, 255).astype(np.uint8)  # fmt: skip
        self.cone, self.shine, self.r2 = cone, shine, r
        self.a, self.b, self.till = soft(r, 5, 192), soft(r, 5, 192), 0.0

    def crop(self, _full=None):
        x, y = np.round(self.pos).astype(int)
        c = self.im[y - 96 : y + 96, x - 96 : x + 96].astype(np.float32)
        while self.t > self.till:  # the scene behind the map changes every 2 seconds
            self.a, self.b, self.till = self.b, soft(self.r2, 5, 192), self.till + 2.0
        f = 1 - (self.till - self.t) / 2.0
        c += (self.shine * ((1 - f) * self.a + f * self.b))[..., None]
        off = np.abs((ANGLE - self.cam + 180) % 360 - 180)
        inside = np.clip((46 - off) / 2, 0, 1) * np.clip((81 - RADIUS) / 3, 0, 1)
        c *= (1 + (self.cone - 1) * inside)[..., None]
        c = np.clip(c, 0, 255).astype(np.uint8)
        a = math.radians(self.cam)
        tip = [(96 + 10 * math.sin(a + d), 96 - 10 * math.cos(a + d)) for d in (0, 2.4, -2.4)]  # fmt: skip
        cv2.fillPoly(c, [np.array(tip, np.int32)], (230, 200, 40))
        return c
