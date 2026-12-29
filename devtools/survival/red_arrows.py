"""Genshin's red enemy arrows: the small red marks on a ring around the character that point to enemies off screen. Returns the turn
(degrees, + = right) that faces each one. Found by HUE (the arrows are pinkish red, about BGR 99/87/255), not by plain RGB limits:
a "blue < 90" rule missed them on 2026-12-29 and she stood still for 14 rounds. The minimap, the top icons, the team list and the
health bar are left out; only marks on the ring around the middle count.
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def arrows(im: np.ndarray, ring=(0.12, 0.45), size=(30, 1500)) -> list:
    h, w = im.shape[:2]
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    m = (((hue <= 8) | (hue >= 172)) & (sat > 140) & (val > 150)).astype(np.uint8)
    m[: int(h * 0.22)] = 0  # top icons, minimap
    m[int(h * 0.91) :] = 0  # health bar, skill buttons
    m[:, int(w * 0.85) :] = 0  # team list
    yy, xx = np.ogrid[:h, :w]
    d = np.hypot(xx - w / 2, yy - h / 2)
    m[(d < h * ring[0]) | (d > h * ring[1])] = 0
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    s = (w / 1920) ** 2  # sizes are for 1920 wide
    out = []
    for i in range(1, n):
        if size[0] * s <= st[i, 4] <= size[1] * s:
            x, y = cen[i]
            t = round(math.degrees(math.atan2(x - w / 2, -(y - h / 2))), 1)
            if all(
                abs((t - o + 180) % 360 - 180) > 12 for o in out
            ):  # the parts of one arrow count once
                out.append(t)
    return out


def nearest(turns: list):
    """The arrow that needs the smallest turn, or None."""
    return min(turns, key=abs) if turns else None
