"""Where the camera looks, read from the small map by comparing it with the same ground seen earlier without the view cone.

    g = Ground()
    scores = g.scores(crop, pos, cam)     # crop: the small map; pos: map pixels, the last known place; cam: the direction believed until now, or None
    view.see(scores)                      # the same 120 numbers as explore_live.heading_scores

``heading_scores`` takes the brightest quarter of the map for the cone, so bright ground beats it. New ground comes in at the rim of the map, where the cone does
not reach, so nearly every spot has been seen without the cone before the cone falls on it. While too little is known (the start, right after a jump) the answer is
``heading_scores``' own.
"""

from __future__ import annotations

import cv2
import numpy as np

SIZE, HALF = 640, 96
REACH, FREE = 84.0, 58.0  # outside this radius, or this many degrees from the middle of the cone, the ground is seen as it is  # fmt: skip
KNOWN = 0.7  # of the directions must be known
ANGLES = np.radians(np.arange(0, 360, 3))
RADII = np.arange(22, 78, 2)
ROWS = (96 - RADII[None] * np.cos(ANGLES)[:, None]).astype(int)
COLS = (96 + RADII[None] * np.sin(ANGLES)[:, None]).astype(int)
yy, xx = np.mgrid[-HALF:HALF, -HALF:HALF] + 0.5
RADIUS, ANGLE = np.hypot(xx, yy), np.degrees(np.arctan2(xx, -yy))
MAP = (RADIUS > 16) & (RADIUS < 92)


class Ground:
    def __init__(self):
        self.ground = np.zeros(
            (SIZE, SIZE), np.float32
        )  # 0: never seen without the cone
        self.origin = None  # map pixels of the corner

    def forget(self) -> None:
        self.origin = None
        self.ground[:] = 0

    def _corner(self, pos) -> tuple:
        x, y = np.round(pos).astype(int)
        if self.origin is None:
            self.origin = np.array([x - SIZE // 2, y - SIZE // 2])
        i, j = x - self.origin[0] - HALF, y - self.origin[1] - HALF
        if (
            min(i, j) < 0 or max(i, j) > SIZE - 2 * HALF
        ):  # near the edge: move the sheet, keep what is still on it
            move = np.array([x - SIZE // 2, y - SIZE // 2]) - self.origin
            m = np.float32([[1, 0, -move[0]], [0, 1, -move[1]]])
            self.ground = cv2.warpAffine(self.ground, m, (SIZE, SIZE), flags=cv2.INTER_NEAREST)  # fmt: skip
            self.origin = self.origin + move
            i = j = SIZE // 2 - HALF
        return i, j

    def scores(self, crop, pos, cam=None) -> np.ndarray:
        g = cv2.blur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3)).astype(np.float32)
        i, j = self._corner(np.asarray(pos, float))
        there = self.ground[j : j + 2 * HALF, i : i + 2 * HALF]
        out = self._compare(g, there)
        if out is None:
            out = _plain(g)
        believed = cam if cam is not None else float(np.argmax(out)) * 3
        bare = MAP & ((RADIUS > REACH) | (np.abs((ANGLE - believed + 180) % 360 - 180) > FREE))  # fmt: skip
        # towards darker quickly, towards brighter slowly: a cone that was taken for ground is forgotten soon
        new = np.where(there == 0, g, np.where(g < there, 0.5 * there + 0.5 * g, 0.95 * there + 0.05 * g))  # fmt: skip
        there[bare] = new[bare]
        return out

    def _compare(self, g, there):
        now, was = g[ROWS, COLS], there[ROWS, COLS]
        known = was > 0
        n = known.sum(1)
        if (n >= 8).mean() < KNOWN:
            return None
        d = np.where(known, np.log((now + 8) / (was + 8)), 0).sum(1) / np.maximum(n, 1)
        ok = n >= 8
        return _window(np.where(ok, d, np.median(d[ok])))


def _window(v) -> np.ndarray:
    """As in explore_live.heading_scores: a window 90 degrees wide."""
    v = v - np.median(v)
    return np.roll(np.convolve(np.r_[v, v[:29]], np.ones(30) / 30, "valid"), 15)


def _plain(g) -> np.ndarray:
    return _window(g[ROWS, COLS].mean(1))
