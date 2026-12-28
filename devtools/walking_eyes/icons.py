"""Is this the walking screen? Looks only at the white strokes of the skill icons and their keys, not at the land that shines through between them.

    eyes = Icons()
    eyes.learn(full)          # a picture on which she surely walks; after a few of them only what is always there is left
    eyes.score(full)          # 0 .. 1: how much of it is there now, chance taken off. None before the first ``learn``

``ex.Hud.score`` compares the whole corner in grey. Bushes, dark rock or the night behind the icons lower it although the icons are there (2026-12-28, one picture looked at by the PC).
Never alone: climbing, swimming, gliding and menus have to stay "no" (icon_check.py counts exactly that on the PC's own pictures).
"""

from __future__ import annotations

import cv2
import numpy as np

CORNER = (0.86, 0.86, 0.99, 0.99)  # x0, y0, x1, y1: as explore_live.normal
WIDE, HIGH = 250, 140  # the corner of a 1920x1080 picture in its own size
LIGHT, STEP, GREY = 150, 32, 70  # a stroke: this bright, so much brighter than around it, so little colour  # fmt: skip
ALWAYS, LEAST = 0.7, 120  # on this share of the learned looks; fewer strokes than this say nothing  # fmt: skip
SHIFTS = [(dx, dy) for dx in (-23, 0, 23) for dy in (-17, 0, 17) if dx or dy]


def strokes(full) -> np.ndarray:
    h, w = full.shape[:2]
    x0, y0, x1, y1 = CORNER
    c = cv2.resize(full[int(h * y0) : int(h * y1), int(w * x0) : int(w * x1)], (WIDE, HIGH), interpolation=cv2.INTER_AREA if w > 1920 else cv2.INTER_CUBIC)  # fmt: skip
    light, dark = c.max(2), c.min(2)
    top = cv2.morphologyEx(dark, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))  # fmt: skip
    return (light > LIGHT) & (top > STEP) & (light.astype(int) - dark < GREY)


class Icons:
    def __init__(self, keep: int = 12):
        self.looks, self.keep = [], keep

    def learn(self, full) -> None:
        """Looks that are spread out in time are worth most: the same land behind the icons teaches nothing."""
        s = strokes(full)
        if s.sum() >= LEAST:
            self.looks = (self.looks + [s])[-self.keep :]

    def always(self):
        if not self.looks:
            return None
        m = np.mean(self.looks, 0) >= ALWAYS
        return m if m.sum() >= LEAST else None

    def score(self, full):
        ref = self.always()
        if ref is None:
            return None
        now = cv2.dilate(strokes(full).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        found = float(now[ref].mean())
        # white flowers or snow are everywhere: how much would be "found" a little beside it?
        chance = max(float(now[np.roll(ref, (dy, dx), (0, 1))].mean()) for dx, dy in SHIFTS)  # fmt: skip
        return 0.0 if chance >= 0.9 else max(0.0, (found - chance) / (1 - chance))
