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


STEP_PX, BACK_PX, AT_PX = (
    12.0,
    220.0,
    10.0,
)  # trail points, how far back, "she is there"
SIDE_PX, FREE_PX, OUT_PX = (
    25.0,
    14.0,
    24.0,
)  # a side way: how far is judged, how far from old ground, "it goes on"
TRY_S, HALT_S, HALT_PX, WALK_S = 16.0, 4.0, 3.0, 15.0


def _unit(way: float):
    return np.array([math.sin(math.radians(way)), -math.cos(math.radians(way))])


class Probe:
    """Back along the own trail, trying ways she never took, a short piece each. First, where the trail turns, straight on: that
    is where another branch goes. Only when all of that failed, the sides."""

    def __init__(self):
        self.trail, self.done, self.tried, self.way, self.node = [], [], [], None, None
        self.sides, self.mark, self.old = False, None, None
        self.since, self.begun, self.tries, self.out = 0.0, 0, 0, 0

    @property
    def active(self) -> bool:
        return bool(self.trail) or self.way is not None

    def begin(self, now: float, pos, history) -> None:
        last, points, gone = np.asarray(pos, float), [], 0.0
        for q in reversed(history):
            q = np.asarray(q, float)
            d = float(np.hypot(*(q - last)))
            if d < STEP_PX:
                continue
            if d > 4 * STEP_PX:  # a jump in the map
                break
            near = [i for i, p in enumerate(points) if np.hypot(*(p - q)) < STEP_PX]
            if near:  # she went in a circle here: cut it out
                del points[near[0] + 1 :]
            else:
                points.append(q)
                gone += d
            last = q
            if gone > BACK_PX:
                break
        self.trail, self.done, self.way, self.sides = points, [], None, False
        self.since, self.begun = now, self.begun + bool(points)
        self.old = np.asarray(history, float).reshape(
            -1, 2
        )  # what she knew when she turned back

    def _untried(self, i: int, walls, history):
        node, back = self.trail[i], self.done[-1] if self.done else None
        if back is None:
            return []
        going = math.degrees(math.atan2(node[0] - back[0], -(node[1] - back[1])))
        hist = np.asarray(history, float).reshape(-1, 2)
        out = []
        for way in range(0, 360, 45):
            turn, p = _off(way, going), node + _unit(way) * SIDE_PX
            if turn > (100 if self.sides else 30):
                continue
            old = float(np.min(np.hypot(*(hist - p).T))) < FREE_PX
            again = any(_off(way, w) < 30 and np.hypot(*(node - n)) < STEP_PX for n, w in self.tried)  # fmt: skip
            if not old and not again and not crosses(walls, node, p):
                out.append((turn, way))
        return [w for _, w in sorted(out)]

    def target(self, now: float, pos, walls, history):
        """Where to walk now, or None: a way that goes on was found, or everything was tried."""
        pos = np.asarray(pos, float)
        if self.way is not None:
            u = _unit(self.way)
            far = float((pos - self.node) @ u) >= OUT_PX
            known = float(np.min(np.hypot(*(self.old - pos).T))) < FREE_PX
            if far and not known:  # it goes on: explore from here
                self.trail, self.way, self.out = [], None, self.out + 1
                return self.node + u * (OUT_PX + 40)
            if np.hypot(*(pos - self.mark[1])) > HALT_PX:
                self.mark = (now, pos)
            if not far and now - self.since < TRY_S and now - self.mark[0] < HALT_S and not walls.blocked(pos, self.way):  # fmt: skip
                return self.node + u * (OUT_PX + 20)
            self.tried.append((self.node, self.way))
            self.way, self.since = None, now
        while self.trail:
            here = [
                i for i, q in enumerate(self.trail) if np.hypot(*(q - pos)) <= AT_PX
            ]
            if not here and now - self.since < WALK_S:
                return self.trail[0]
            i = here[-1] if here else 0  # points she has already passed need no visit
            self.done += self.trail[:i]
            del self.trail[:i]
            ways = self._untried(0, walls, history) if here else []
            if ways:
                self.node, self.way, self.since = pos.copy(), ways[0], now
                self.mark, self.tries = (now, pos), self.tries + 1
                return self.node + _unit(ways[0]) * (OUT_PX + 20)
            self.done.append(self.trail.pop(0))
            self.since = now
            if (
                not self.trail and not self.sides
            ):  # once more, back the other way, now the sides too
                self.sides, self.trail, self.done = True, self.done[::-1][1:], self.done[-1:]  # fmt: skip
        return None
