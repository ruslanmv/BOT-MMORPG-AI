"""Read Genshin's big map (M) and choose where to go next: along a road, to ground she has not walked yet (the owner, 2026-12-28:
"check the map and do explorations that make sense, not walk towards a mountain or wall"). Pictures in, a compass way out; no keys.

    g = bigmap.read(picture)               # 1280x720 or any 16:9 size; the map opens centred on her, north up
    g.player                               # (x, y) of her cyan arrow, or None
    bigmap.goal(g, visited_ways=[90.0])    # {"way": compass degrees (0 north, 90 east), "px": distance on the map, "road": True}

Colours measured on the owner's PC (2026-12-28, Windwail Highland, default zoom): her arrow HSV (95, 255, 255); roads about
(28, 77, 173), light beige; water (93, 165, 158); grass and hills (34-44, 135-156, 85-106). Map labels, icons and the left menu are
masked. Nothing is clicked here: opening and closing the map (Escape only while it is open) stays with the caller.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

W, H = 1280, 720
# the left menu, the top-right buttons, the zoom bar and the region text at the bottom right are not map
MASK = (
    (0, 0, 245, 175),
    (1040, 0, 1280, 60),
    (10, 280, 55, 440),
    (990, 650, 1280, 720),
    (10, 655, 60, 705),
)
NEAR, FAR = (
    90,
    330,
)  # a goal this far on the map: further than a run, not across the region


@dataclass
class BigMap:
    player: tuple | None
    road: np.ndarray  # bool mask, 720 x 1280
    water: np.ndarray


def _masked(m: np.ndarray) -> np.ndarray:
    for x0, y0, x1, y1 in MASK:
        m[y0:y1, x0:x1] = False
    return m


def read(bgr) -> BigMap:
    im = (
        cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
        if bgr.shape[:2] != (H, W)
        else bgr
    )
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    arrow = ((h >= 88) & (h <= 100) & (s >= 220) & (v >= 230)).astype(np.uint8)
    road = _masked(
        (h >= 18) & (h <= 35) & (s >= 35) & (s <= 115) & (v >= 140) & (v <= 220)
    )
    water = _masked((h >= 85) & (h <= 105) & (s >= 100) & (v >= 90) & (v < 230))
    n, lab, stat, mid = cv2.connectedComponentsWithStats(arrow)
    best = None
    for i in range(1, n):
        x, y, w, hh, area = stat[i]
        if (
            40 <= area <= 900 and w <= 45 and hh <= 45
        ):  # her arrow, not a teleport icon's cyan dot or a lake's glint
            d = math.hypot(
                mid[i][0] - W / 2, mid[i][1] - H / 2
            )  # the map opens centred on her
            if best is None or d < best[0]:
                best = (d, (float(mid[i][0]), float(mid[i][1])))
    return BigMap(best[1] if best and best[0] < 200 else None, road, water)


def compass(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dx, -dy)) % 360


def goal(g: BigMap, visited_ways=(), step: int = 6) -> dict | None:
    """A road point NEAR..FAR away, with no water on the straight line to it, in the way least like the ways already taken."""
    if g.player is None:
        return None
    px, py = g.player
    ys, xs = np.nonzero(g.road[::step, ::step])
    xs, ys = xs * step, ys * step
    d = np.hypot(xs - px, ys - py)
    pick = (d >= NEAR) & (d <= FAR)
    best = None
    for x, y, dist in zip(xs[pick], ys[pick], d[pick]):
        line = np.linspace(0, 1, 24)
        lx, ly = (px + (x - px) * line).astype(int), (py + (y - py) * line).astype(int)
        if g.water[ly.clip(0, H - 1), lx.clip(0, W - 1)].mean() > 0.05:
            continue  # across water: not this way
        way = compass(x - px, y - py)
        apart = min(
            (abs((way - v + 180) % 360 - 180) for v in visited_ways), default=180.0
        )
        score = apart + 0.05 * dist  # new ways first, then further
        if best is None or score > best[0]:
            best = (score, way, dist)
    return (
        None
        if best is None
        else {"way": round(best[1], 1), "px": round(float(best[2])), "road": True}
    )
