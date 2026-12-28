"""Compare annotated routes in saved maps. No screen capture or control.

Both views must be north-up for the same place and layer. Supply corresponding
static landmarks in pixels, with minimap coordinates relative to the player.
The final landmark is reserved for verification. See DUAL_MAP.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np


def locate(mini, large, tolerance=2.0):
    """Fit scale and translation on separated landmarks. Return big-map pixels or None."""
    a, b = np.asarray(mini, float), np.asarray(large, float)
    if a.ndim != 2 or a.shape[1] != 2 or len(a) < 4 or a.shape != b.shape:
        return None
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        return None
    if not math.isfinite(tolerance) or tolerance <= 0:
        return None
    for points in (a, b):
        if len(np.unique(points, axis=0)) < len(points):
            return None
    fit = a[:-1] - a[:-1].mean(axis=0)
    # Reject marks clustered in a corner, or all on the same road.
    hull = cv2.convexHull(a[:-1].astype(np.float32))
    if (
        np.linalg.svd(fit, compute_uv=False)[-1] < 8
        or cv2.pointPolygonTest(hull, (0, 0), False) < 0
    ):
        return None
    scale = np.sum(fit * (b[:-1] - b[:-1].mean(axis=0))) / np.sum(fit**2)
    player = b[:-1].mean(axis=0) - scale * a[:-1].mean(axis=0)
    errors = np.linalg.norm(a * scale + player - b, axis=1)
    if scale <= 0 or errors.max() > tolerance:
        return None
    return tuple(map(float, player))


@dataclass(frozen=True)
class Route:
    name: str
    points: tuple  # big-map pixel coordinates after the current position
    return_verified: bool


def choose(player, routes, *, road, possible_drop, forbidden, gap, radius=3):
    """Rank routes that agree with the forward scan. Return a name only.

    forbidden includes unknown space, water and confirmed hazards. possible_drop
    is a weak annotation, not height. All three are same-size boolean masks.
    gap is the Scan suggestion in world degrees, or None for unknown.
    """
    if player is None or gap is None or not math.isfinite(gap):
        return None
    masks = (road, possible_drop, forbidden)
    if any(
        m is None or m.dtype != bool or m.ndim != 2 or m.shape != road.shape
        for m in masks
    ):
        return None
    if radius < 1:
        raise ValueError("Allow space for the body and registration uncertainty")
    height, width = road.shape
    ranked = []
    kernel = np.ones((2 * radius + 1, 2 * radius + 1), np.uint8)
    # Count route positions near a contour, not the area covered by its ink.
    # Otherwise a one-pixel warning gets diluted as uncertainty grows.
    caution = cv2.dilate(possible_drop.astype(np.uint8), kernel)
    blocked = cv2.dilate(forbidden.astype(np.uint8), kernel)
    for route in routes:
        if route.return_verified is not True or not route.points:
            continue
        path = np.asarray([player, *route.points], float)
        if (
            not np.isfinite(path).all()
            or np.any(path < radius)
            or np.any(path > np.array([width - 1, height - 1]) - radius)
        ):
            continue
        delta = np.diff(path, axis=0)
        dx, dy = delta[0]
        if math.hypot(dx, dy) <= radius:
            continue
        first = math.degrees(math.atan2(dx, -dy))
        if abs((first - gap + 180) % 360 - 180) > 15:
            continue
        # Inspect the whole corridor. A one-pixel stream may cross between vertices.
        trace = np.zeros(road.shape, np.uint8)
        cv2.polylines(trace, [np.rint(path).astype(np.int32)], False, 1)
        along = trace > 0
        if np.any(blocked[along]):
            continue
        length = np.linalg.norm(delta, axis=1).sum()
        # Design coefficients only. A road can never cancel an exclusion.
        score = length * (1 + 0.75 * caution[along].mean() - 0.1 * road[along].mean())
        ranked.append((float(score), route.name))
    return min(ranked)[1] if ranked else None
