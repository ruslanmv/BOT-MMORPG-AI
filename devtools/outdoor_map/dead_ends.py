"""Leave a dead end soon, and try another way: what the walls met so far say about the ground behind them.

The minimap does not show cliffs, so ground behind one looks like the best place to go to, again and again (checks/FORK_MEMORY.md).
Everything here comes from the walls that are already saved with the map: nothing new is stored.
"""

from __future__ import annotations

import math

import numpy as np

BEHIND_PX, SIDE_DEG = (
    70.0,
    40.0,
)  # ground this far behind a wall, this wide, is not a goal
NEAR_PX, LAST_S, WALLS = 35.0, 45.0, 3
NEW_S, FEW_NEW = 30.0, 3
PER_PX = 0.15  # squares of unknown ground that one pixel of walking back is worth


def _off(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def behind(walls, p) -> bool:
    """Is this place behind a wall she has walked against?"""
    p = np.asarray(p, float)
    for at, way in walls.walls:
        d = p - at
        n = float(np.hypot(*d))
        if (
            4.0 < n < BEHIND_PX
            and _off(math.degrees(math.atan2(d[0], -d[1])), way) <= SIDE_DEG
        ):
            return True
    return False


def crosses(walls, pos, target) -> bool:
    """Does the straight way there run into a known wall?"""
    pos = np.asarray(pos, float)
    d = np.asarray(target, float) - pos
    n = float(np.hypot(*d))
    if n < 1:
        return False
    way, u = math.degrees(math.atan2(d[0], -d[1])), d / n
    for at, w in walls.walls:
        along = float((at - pos) @ u)
        if (
            -6 < along < n
            and _off(way, w) <= 60
            and np.hypot(*(at - pos - along * u)) < 9
        ):
            return True
    return False


def worth(cov, walls, radius: int = 3):
    """Like memory.edge_score, without the unknown squares behind known walls."""
    seen = {}

    def open_square(c):
        if c not in seen:
            seen[c] = c not in cov.cells and not behind(walls, (np.array(c) + 0.5) * cov.cell)  # fmt: skip
        return seen[c]

    def score(p):
        cx, cy = (np.asarray(p, float) // cov.cell).astype(int)
        return sum(
            open_square((int(cx) + dx, int(cy) + dy))
            for dx in range(-radius, radius + 1)
            for dy in range(-radius, radius + 1)
        )

    return score


class DeadEnd:
    """Several walls close together in a short time and hardly any new ground: this way leads nowhere."""

    def __init__(self):
        self.met, self.found = [], 0

    def wall(self, now: float, pos) -> None:
        self.met = [(t, p) for t, p in self.met if now - t < LAST_S] + [(now, np.asarray(pos, float))]  # fmt: skip

    def here(self, now: float, pos, news) -> bool:
        near = sum(now - t < LAST_S and np.hypot(*(p - pos)) < NEAR_PX for t, p in self.met)  # fmt: skip
        if near < WALLS or sum(now - t < NEW_S for t in news) > FEW_NEW:
            return False
        self.met, self.found = [], self.found + 1
        return True
