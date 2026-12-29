"""Genshin's red enemy arrows: the small red marks on a ring around the character that point to enemies off screen. Returns the turn
(degrees, + = right) that faces each one. Found by HUE (the arrows are pinkish red, about BGR 99/87/255), not by plain RGB limits:
a "blue < 90" rule missed them on 2026-12-29 and she stood still for 14 rounds. The minimap, the top icons, the team list and the
health bar are left out. Since the evening of 2026-12-29 a mark must also look like an arrow: on the ring, as wide as high, one even red and
no other red around it. Before, rocks and wood at sunset, camp fires and the bars of enemies were taken for arrows (seen in the owner's pictures).
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def arrows(im: np.ndarray, ring=(0.34, 0.50), size=(35, 1000)) -> list:
    h, w = im.shape[:2]
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = (hue <= 8) | (hue >= 172)
    m = (red & (sat > 125) & (val > 150)).astype(np.uint8)
    reddish = ((hue <= 18) | (hue >= 165)) & (sat > 70)
    m[: int(h * 0.22)] = 0  # top icons, minimap
    m[int(h * 0.94) :] = 0  # health bar, skill buttons
    m[:, int(w * 0.85) :] = 0  # team list
    yy, xx = np.ogrid[:h, :w]
    d = np.hypot(xx - w / 2, yy - h / 2)
    m[(d < h * ring[0]) | (d > h * ring[1])] = 0
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    k = w / 1920  # sizes are for 1920 wide
    out = []
    for i in range(1, n):
        x0, y0, bw, bh, area = st[i]
        if not size[0] * k * k <= area <= size[1] * k * k:
            continue
        if max(bw, bh) > 48 * k or max(bw, bh) > 2.0 * min(bw, bh):  # a bar, a flame, a crack in a rock
            continue
        g = max(3, round(12 * k))
        y, x = slice(max(0, y0 - g), y0 + bh + g), slice(max(0, x0 - g), x0 + bw + g)
        own = lab[y, x] == i
        around = cv2.dilate(own.astype(np.uint8), np.ones((2 * g + 1,) * 2, np.uint8), iterations=1) > 0  # fmt: skip
        edge = cv2.dilate(own.astype(np.uint8), np.ones((max(3, round(9 * k)) | 1,) * 2, np.uint8)) > 0  # fmt: skip
        around &= ~edge  # its own soft edge says nothing
        if not around.any() or reddish[y, x][around].mean() > 0.35:
            continue
        if np.median(val[y, x][own]) < 200 or np.median(sat[y, x][own]) > 188:
            continue
        cx, cy = cen[i]
        t = round(math.degrees(math.atan2(cx - w / 2, -(cy - h / 2))), 1)
        if all(abs((t - o + 180) % 360 - 180) > 12 for o in out):  # the parts of one arrow count once
            out.append(t)
    return out


def nearest(turns: list):
    """The arrow that needs the smallest turn, or None."""
    return min(turns, key=abs) if turns else None
