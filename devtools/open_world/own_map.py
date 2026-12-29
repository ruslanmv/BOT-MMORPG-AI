"""An own map for a walker that gets no position: made only from its keys, its turns, the marker's direction and walls it met or saw.

    nav = Navigator()
    way, walk = nav.step(t, yaw, marker, moving, closed)      # ten times a second; way in degrees like yaw, or None: look round

No game in here, so any game with a marker can use it: ``yaw`` grows to the left (Luanti), x = -sin(yaw), z = cos(yaw), metres.
``marker``: its direction in degrees like yaw, None when it is not in the picture. ``moving``: does the picture move while "w" is held.
``closed``: ways the eyes call closed, {-45: True, 0: False, 45: False}, minus = right; None without eyes. docs/open-world-m1-task.md.
"""

from __future__ import annotations

import heapq
import math

import numpy as np

CELL = 2.0  # metres
SPEED = 4.0  # metres a second, the game's walking speed
FAR = np.arange(20.0, 171.0, 2.0)  # how far away the marker may be at the start
HIT, SEEN = 40.0, 6.0  # what a cell costs where she ran into something, where the eyes said closed
SEEN_FOR = 60.0  # seconds a warning of the eyes stays on the map
PLAN_S = 0.7
STEPS = [(i, k) for i in (-1, 0, 1) for k in (-1, 0, 1) if i or k]


def wrap(a: float) -> float:
    return (a + 180) % 360 - 180


def ahead(p, way: float, far: float):
    a = math.radians(way)
    return p[0] - far * math.sin(a), p[1] + far * math.cos(a)


def cell(p) -> tuple:
    return round(p[0] / CELL), round(p[1] / CELL)


class Navigator:
    def __init__(self):
        self.p = (0.0, 0.0)
        self.t = self.planned = None
        self.first = None  # the marker's direction at the start
        self.error = 0.5 * ((FAR - 110.0) / 40.0) ** 2  # how badly each distance fits what was seen
        self.last_seen = (1e9, 1e9)
        self.hit, self.seen, self.walked = {}, {}, set()
        self.tried = []  # (place, way) of everything she ran into
        self.failed = {}  # (cell, step to a neighbour) -> how often it did not work: harder than any guess about cells
        self.way, self.path, self.still_since = None, [], None

    def goal(self):
        if self.first is None:
            return None
        return ahead((0.0, 0.0), self.first, float(FAR[int(self.error.argmin())]))

    def _marker(self, way: float) -> None:
        if self.first is None:
            self.first = way
        # the same place twice says nothing new about the distance
        if math.dist(self.p, self.last_seen) < 1.5:
            return
        self.last_seen = self.p
        a = math.radians(self.first)
        dx, dz = -FAR * math.sin(a) - self.p[0], FAR * math.cos(a) - self.p[1]
        off = (np.degrees(np.arctan2(-dx, dz)) - way + 180) % 360 - 180
        # an own position drifts, so a single look never decides
        self.error = 0.98 * self.error + np.minimum((off / 6.0) ** 2, 9.0)

    def _wall(self, way: float, t: float, hit: bool) -> None:
        store, far = (self.hit, 1.6) if hit else (self.seen, 3.6)
        for side in (-1.0, 0.0, 1.0):
            q = cell(ahead(ahead(self.p, way, far), way + 90, side * CELL))
            if q != cell(self.p):
                store[q] = t
        if hit:
            self.tried = [*self.tried[-200:], (self.p, way)]
            a = cell(self.p)
            for step in STEPS:
                if abs(wrap(math.degrees(math.atan2(-step[0], step[1])) - way)) < 50:
                    self.failed[a, step] = self.failed.get((a, step), 0) + 1

    def clear(self, q) -> bool:
        """Nothing she ran into lies on the straight line from here to ``q``, and that way did not fail here before."""
        x, z = q[0] * CELL - self.p[0], q[1] * CELL - self.p[1]
        way = math.degrees(math.atan2(-x, z))
        if any(math.dist(self.p, p) < 1.5 and abs(wrap(w - way)) < 35 for p, w in self.tried):  # fmt: skip
            return False
        n = max(1, int(math.dist(self.p, (q[0] * CELL, q[1] * CELL)) / 0.5))
        line = {cell((self.p[0] + (q[0] * CELL - self.p[0]) * i / n, self.p[1] + (q[1] * CELL - self.p[1]) * i / n)) for i in range(1, n + 1)}  # fmt: skip
        return not any(c in self.hit for c in line - {cell(self.p)})

    def cost(self, q, t: float) -> float:
        c = 0.8 if q in self.walked else 1.0
        c += HIT if q in self.hit else 0.0
        if q in self.seen and t - self.seen[q] < SEEN_FOR and q not in self.walked:
            c += SEEN
        # a little room to things she ran into
        c += 1.5 * any((q[0] + i, q[1] + k) in self.hit for i in (-1, 0, 1) for k in (-1, 0, 1))  # fmt: skip
        return c

    def plan(self, t: float, most: int = 6000) -> list:
        a, b = cell(self.p), cell(self.goal())
        far = lambda q: 0.8 * math.dist(q, b)  # noqa: E731
        best, back, queue = {a: 0.0}, {}, [(far(a), a)]
        near = min_q = a
        min_far = far(a)
        while queue and most:
            f, q = heapq.heappop(queue)
            most -= 1
            if q == b:
                near = q
                break
            if far(q) < min_far:
                min_far, min_q = far(q), q
            for i, k in STEPS:
                n = q[0] + i, q[1] + k
                g = best[q] + math.hypot(i, k) * self.cost(n, t)
                g += HIT * self.failed.get((q, (i, k)), 0)
                if g < best.get(n, 1e18):
                    best[n], back[n] = g, q
                    heapq.heappush(queue, (g + far(n), n))
        else:
            near = min_q
        out = [near]
        while out[-1] in back:
            out.append(back[out[-1]])
        return out[::-1]

    def step(self, t: float, yaw: float, marker, moving: bool, closed=None, held: bool = True):  # fmt: skip
        """``held``: "w" was down since the last step."""
        dt = 0.0 if self.t is None else min(0.5, t - self.t)
        self.t = t
        if held and moving:
            self.p = ahead(self.p, yaw, SPEED * dt)
            self.walked.add(cell(self.p))
            self.still_since = None
        new = False
        if held and not moving:
            self.still_since = self.still_since or t
            if t - self.still_since >= 0.4:  # she stands against something
                self._wall(yaw, t, True)
                self.still_since, new = None, True
        if marker is not None:
            self._marker(marker)
        for side, shut in (closed or {}).items():
            q = cell(ahead(self.p, yaw - side, 3.6))
            if shut:
                new |= q not in self.seen
                self._wall(yaw - side, t, False)
            else:
                self.seen.pop(q, None)
        if self.first is None:
            return None, False
        if new or self.planned is None or t - self.planned >= PLAN_S:
            self.path, self.planned = self.plan(t), t
        # aim a little ahead on the way: straight lines, no zigzag between cells
        ways = self.path[1:4] or self.path
        to = next((q for q in reversed(ways) if self.clear(q)), ways[0])
        x, z = to[0] * CELL - self.p[0], to[1] * CELL - self.p[1]
        if len(self.path) <= 3 and marker is not None and self.clear(self.path[-1]):
            self.way = marker  # nearly there: her own place is less sure than the marker
        elif math.hypot(x, z) > 0.5:
            self.way = math.degrees(math.atan2(-x, z))
        return self.way, abs(wrap(self.way - yaw)) < 40 if self.way is not None else False  # fmt: skip
