"""Find the red health bars above enemies, near ones, half covered ones and those with fire or red cloth behind them too. Colour and shape only.

    from bars import find          # the same answer as enemy_eyes/healthbar.find: boxes (x0, y0, x1, y1), 0..1 of the picture, the longest first

How it differs from healthbar.py: a bar is one flat colour with a straight upper and lower edge. So red that is higher than any bar is cut away column by
column, instead of throwing away the whole blob; pieces at the same height with the same colour belong together; then colour and edges decide, not the length.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Bar:
    """Sizes are shares of the picture's height, so they fit every resolution."""

    hue: int = 6
    least_colour: int = 120
    most_colour: int = 210
    least_light: int = 200
    thin: float = 0.0028
    thick: float = 0.021
    piece: float = 0.0075  # a shorter piece of a covered bar is not looked at
    short: float = 0.0148
    long: float = 0.26
    gap: float = 0.09  # so much may be covered between two pieces
    wide: float = 3.0
    flat: float = 9.0  # how much the colour may vary along the bar
    edge: float = 40.0  # colour step to the row above and below ...
    edges: float = 0.7  # ... on this share of the length
    filled: float = 0.85
    around: float = 0.06  # share of the bar's own colour in the space around it: the strokes of a red number have more
    ignore: tuple = ((0.0, 0.0, 1.0, 0.12), (0.0, 0.85, 1.0, 1.0), (0.8, 0.0, 1.0, 1.0))  # fmt: skip


def _pieces(red, bar, H):
    k = max(5, round(bar.piece * H)) | 1  # odd: an even one moves everything by a pixel
    n = (round(bar.thick * H) + 2) | 1
    high = cv2.morphologyEx(red, cv2.MORPH_OPEN, np.ones((n, 1), np.uint8))  # fmt: skip
    rows = cv2.morphologyEx(red & ~high, cv2.MORPH_OPEN, np.ones((1, k), np.uint8))
    return cv2.connectedComponentsWithStats(rows, connectivity=4)[2][1:]


def _step(im, y0, y1, x0, x1, colour):
    """Share of the columns in which the row outside is clearly another colour, above and below."""
    out = []
    for y in (y0, y1):
        if not 0 <= y < im.shape[0]:
            return 0.0
        d = np.abs(im[y, x0:x1].astype(np.float32) - colour).sum(1)
        out.append(d)
    return out


def _around(im, x0, y0, x1, y1, colour) -> float:
    """How much of exactly this red there is just above and below, a little past the ends too. Fire and cloth are other reds; a digit is the same one."""
    t = y1 - y0
    rim, far = max(2, t // 4), max(6, 2 * t)
    a, b = max(0, x0 - 2 * t), x1 + 2 * t
    parts = [im[max(0, y0 - rim - far) : max(0, y0 - rim), a:b], im[y1 + rim : y1 + rim + far, a:b]]  # fmt: skip
    near = np.concatenate([p.reshape(-1, 3) for p in parts]).astype(np.float32)
    return float((np.abs(near - colour).max(1) < 14).mean()) if len(near) else 0.0


def _straight(im, x, y, w, t, colour) -> bool:
    """The upper and the lower edge lie at the same height at the left and at the right end, and nothing of this colour hangs on them. A petal gets thin
    at its ends, a rope or a roof is hardly ever level to the pixel, and a digit goes on at one end."""
    m = max(3, t // 2)
    if y - m < 0 or y + t + m > im.shape[0]:
        return False
    same = np.abs(im[y - m : y + t + m, x : x + w].astype(np.float32) - colour).max(2) < 30  # fmt: skip
    k = max(3, w // 5)
    band = same[m - 2 : m + t + 2]
    rows = np.arange(len(band))[:, None]
    middle = [(p * rows).sum() / max(1, p.sum()) for p in (band[:, 2 : 2 + k], band[:, -2 - k : -2])]  # fmt: skip
    core = same[m + (t > 2) : m + t - (t > 2)]  # the outermost rows are blurred
    n = 2 + t // 4
    corners = min(core[:, 2 : 2 + n].mean(), core[:, -2 - n : -2].mean())
    high = band.sum(0)
    q = max(2, w // 10)
    tapers = min(high[2 : 2 + q].mean(), high[-2 - q : -2].mean()) < 0.85 * np.median(high)  # fmt: skip
    # two rows further out there is nothing of it left; a petal is higher in the middle
    hangs = max(same[m - 2].mean(), same[m + t + 1].mean())
    return (
        abs(middle[0] - middle[1]) < 0.4
        and corners > 0.85
        and hangs < 0.1
        and not tapers
    )


def find(bgr, bar: Bar = Bar()) -> list:
    H, W = bgr.shape[:2]
    if H < 1000:  # its edges and corners need the pixels: 720p made 2 to 4 % wrong bars
        W, H = round(W * 1080 / H), 1080
        bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_CUBIC)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lo, hi = (bar.least_colour, bar.least_light), (bar.most_colour, 255)
    red = cv2.inRange(hsv, (0, *lo), (bar.hue, *hi)) | cv2.inRange(hsv, (180 - bar.hue, *lo), (180, *hi))  # fmt: skip
    for x0, y0, x1, y1 in bar.ignore:
        red[int(y0 * H) : int(y1 * H), int(x0 * W) : int(x1 * W)] = 0
    if not red.any():
        return []
    good, thin = [], max(2, int(bar.thin * H) - 1)
    away = max(2, round(0.0028 * H))
    for x, y, w, t, _ in _pieces(red, bar, H):
        # rows that are red almost all along; the blurred ones at the edge do not count
        full = np.flatnonzero((red[y : y + t, x : x + w] > 0).mean(1) >= bar.filled)
        if len(full) < 1 or full[-1] - full[0] + 1 != len(full):
            continue
        y, t = y + int(full[0]), len(full)
        if not thin <= t <= bar.thick * H + 1:
            continue
        rim = 0 if t < 3 else 1 if t < 8 else 2
        inside = bgr[y + rim : y + t - rim, x + 2 : x + w - 2].astype(np.float32).mean(0)  # fmt: skip
        if len(inside) < 4 or float(inside.std(0).max()) > bar.flat:
            continue
        colour = np.median(inside, 0)
        step = _step(bgr, y - away, y + t + away - 1, x, x + w, colour)
        if not isinstance(step, list):
            continue
        if not _straight(bgr, x, y, w, t, colour):
            continue
        good.append([x, y, x + w, y + t, colour, w, (step[0] > bar.edge).sum(), (step[1] > bar.edge).sum()])  # fmt: skip
    good.sort(key=lambda g: g[0])
    whole: list = []
    for g in good:  # pieces of one bar: same rows, same colour, not far apart
        for b in whole:
            if abs(b[1] - g[1]) <= 2 and abs(b[3] - g[3]) <= 2 and 0 <= g[0] - b[2] <= bar.gap * H and np.abs(b[4] - g[4]).max() < 9:  # fmt: skip
                b[2], b[5], b[6], b[7] = g[2], b[5] + g[5], b[6] + g[6], b[7] + g[7]
                break
        else:
            whole.append(list(g))
    out = []
    for x0, y0, x1, y1, colour, w, up, down in whole:
        if bar.short * H <= w and w >= 1.5 * (y1 - y0) and x1 - x0 <= bar.long * H and x1 - x0 >= bar.wide * (y1 - y0) and min(up, down) >= bar.edges * w and _around(bgr, x0, y0, x1, y1, colour) <= bar.around:  # fmt: skip
            out.append((x0 / W, y0 / H, x1 / W, y1 / H))
    return sorted(out, key=lambda b: b[0] - b[2])
