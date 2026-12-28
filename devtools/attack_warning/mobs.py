"""Where are the enemies that noticed her? From the game's own red mark on the ground (it also shows the ones out of sight) and from
health bars. Pictures in, directions out; no keys.

    m = Mobs()
    m.look(t, picture, cam, bars=[-20.0])      # cam: compass degrees of the camera, bars: degrees from straight ahead
    m.near(t)                                  # [Mob(way=compass degrees, by="mark"/"bar", t=last seen)], also the ones behind her
    m.marker(t, cam)                           # for judge.Signs(marker=...): degrees from straight ahead, or None

The colour comes from ONE mark the owner cut out (2026-12-28, 53 x 35 pixels, RGB about 251, 93, 114). The mark points to an enemy that
noticed her and is out of sight (the owner, 2026-12-28).

``Ring``: 28 real marks from the PC lie on one thin ring round the MIDDLE OF THE SCREEN (0.0012 of the height off, on average), not round her
feet as first guessed. The first guess had cut off everything but the two sides, so the top (enemy ahead) and the bottom (enemy behind) are
worked out from the sides, not seen: until someone saw marks there too, ``measured`` stays false and nothing may act on it. To look for them use
``WIDE``."""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Ring:
    x: float = 0.5  # middle of the ring, share of the picture
    y: float = 0.472
    flat: float = 0.84  # the ring is this much lower than wide
    inner: float = 0.445  # the marks sit at 0.472 of the picture's height; before flattening
    outer: float = 0.5
    measured: bool = False


WIDE = Ring(inner=0.3, outer=0.65)  # for measuring only: also shows marks the thin ring would miss


@dataclass
class Mob:
    way: float  # compass degrees
    by: str
    t: float


def find(bgr, ring: Ring = Ring()) -> list:
    """(degrees from straight ahead, x, y) of each red mark, x and y as shares of the picture."""
    H, W = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    # pinkish red: a health bar is purer red (hue near 0), fire is orange
    red = ((h >= 170) & (h <= 178) & (s >= 105) & (s <= 215) & (v >= 200)).astype(np.uint8)
    # bracket and square belong together: close the small gap between them
    k = max(3, round(H * 0.006)) | 1
    joined = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    n, lab, stat, mid = cv2.connectedComponentsWithStats(joined)
    out = []
    for i in range(1, n):
        x, y, w, hh, _ = stat[i]
        if not (0.012 <= hh / H <= 0.07 and 0.012 <= w / H <= 0.09 and w <= 3.5 * hh and hh <= 2.5 * w):
            continue
        part = lab[y : y + hh, x : x + w] == i
        share = red[y : y + hh, x : x + w][part].sum() / (w * hh)
        if not 0.2 <= share <= 0.8:  # a filled block or a few loose pixels
            continue
        dx, dy = mid[i][0] - ring.x * W, (mid[i][1] - ring.y * H) / ring.flat
        if ring.inner <= math.hypot(dx, dy) / H <= ring.outer:
            out.append((math.degrees(math.atan2(dx, -dy)), mid[i][0] / W, mid[i][1] / H))
    return out


def apart(a, b) -> float:
    return abs((a - b + 180) % 360 - 180)


class Mobs:
    """Remembers enemies by compass, so they stay where they are when the camera turns and after they leave the picture."""

    SAME, KEEP_S, FRESH_S = 30.0, 6.0, 1.2

    def __init__(self, ring: Ring = Ring()):
        self.ring, self.known, self.maybe = ring, [], []

    def look(self, t, bgr, cam, bars=()) -> None:
        seen = [("mark", (cam + d) % 360) for d, _, _ in find(bgr, self.ring)]
        seen += [("bar", (cam + b) % 360) for b in bars]
        sure = []
        for by, way in seen:  # believed on the second look: a single one may be a flower or a flame
            old = next((m for m in self.known if m not in sure and apart(m.way, way) <= self.SAME), None)  # fmt: skip
            if old:
                old.way, old.t, old.by = way, t, by
                sure.append(old)
            elif any(b == by and apart(w, way) <= self.SAME and t - at <= 1.0 for b, w, at in self.maybe):  # fmt: skip
                sure.append(Mob(way, by, t))
                self.known.append(sure[-1])
        self.maybe = [(b, w, at) for b, w, at in self.maybe if t - at <= 1.0] + [(b, w, t) for b, w in seen]  # fmt: skip
        self.known = [m for m in self.known if t - m.t <= self.KEEP_S]

    def near(self, t) -> list:
        return [m for m in self.known if t - m.t <= self.KEEP_S]

    def marker(self, t, cam):
        if not self.ring.measured:
            return None
        marks = [m for m in self.known if m.by == "mark" and t - m.t <= self.FRESH_S]
        ways = [(m.way - cam + 180) % 360 - 180 for m in marks]
        return min(ways, key=abs, default=None)
