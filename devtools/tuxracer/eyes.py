"""What the player sees, from the game picture only: fish, how blocked the way is by trees, and whether it moves."""

from __future__ import annotations

import cv2
import numpy as np

LOW, HIGH = 150, 335  # rows where fish can be: below the mountains


def fish(img) -> list:
    """[(x from the middle -1..1, row, size)] with the nearest (lowest in the picture) first."""
    part = cv2.cvtColor(img[LOW:HIGH], cv2.COLOR_RGB2HSV)
    m = ((part[..., 0] > 98) & (part[..., 0] < 126) & (part[..., 1] > 95) & (part[..., 2] > 70)).astype(np.uint8)  # fmt: skip
    m[230 - LOW :, 508:] = 0  # the speed gauge
    m[: 215 - LOW, 588:630] = 0  # the energy bar
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 5), np.uint8))
    n, _, box, mid = cv2.connectedComponentsWithStats(m)
    out = []
    for (x, y, w, h, area), (cx, cy) in zip(box[1:], mid[1:]):
        if area < 5 or w < 4 or w > 170 or h > 75 or w < h or y == 0:
            continue
        a, b = max(0, y - 6), min(part.shape[0], y + h + 6)
        around = part[a:b, max(0, x - 8) : x + w + 8].reshape(-1, 3)
        if np.mean((around[:, 1] < 75) & (around[:, 2] > 165)) < 0.35:
            continue  # not lying on snow: a piece of sky or a tree
        out.append((cx / 320 - 1, cy + LOW, float(area)))
    return sorted(out, key=lambda f: -f[1])


def trees(img, bands=9) -> np.ndarray:
    """Share of dark ground-near picture in ``bands`` columns, left to right, 0..1. The penguin itself is left out."""
    g = img[165:262, :588].max(2)
    dark = (g < 105).astype(np.float32)
    dark[60:, 270:370] = 0
    return np.array([c.mean() for c in np.array_split(dark, bands, axis=1)])


class Motion:
    """Is the picture moving? A penguin stuck at a tree sees the same picture again and again."""

    def __init__(self):
        self.last, self.speed = None, 20.0

    def step(self, img) -> float:
        s = cv2.resize(img[120:330, 40:500], (46, 21), interpolation=cv2.INTER_AREA).astype(np.float32)  # fmt: skip
        if self.last is not None:
            self.speed = 0.9 * self.speed + 0.1 * float(np.abs(s - self.last).mean())
        self.last = s
        return self.speed
