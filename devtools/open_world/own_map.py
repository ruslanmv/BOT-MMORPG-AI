"""An own map for a walker that gets no position: made only from its keys, its turns, the marker's direction and walls it met or saw.

    nav = Navigator()
    way, walk = nav.step(t, yaw, marker, moving, closed)      # ten times a second; way in degrees like yaw, or None: look round

No game in here, so any game with a marker can use it: ``yaw`` grows to the left (Luanti), x = -sin(yaw), z = cos(yaw), metres.
``marker``: its direction in degrees like yaw, None when it is not in the picture. ``moving``: does she get on while "w" is held; None =
cannot be said. ``late``: a "no" means that she already stood for so many seconds; those steps are taken back.
``metres``: how far the marker is over the ground, when it can be read; with its direction this tells her own place, like a compass and a
map, and whether she really gets on. When she has not seen the marker for a while she stops and looks for it.
``closed``: ways the eyes call closed, {-45: True, 0: False, 45: False}, minus = right; None without eyes. docs/open-world-m1-task.md.
"""

from __future__ import annotations

import heapq
import math
from collections import deque

import numpy as np

CELL = 2.0  # metres
SPEED = 4.0  # metres a second, the game's walking speed
FAR = np.arange(20.0, 171.0, 2.0)  # how far away the marker may be at the start
HIT, SEEN = 40.0, 6.0  # what a cell costs where she ran into something, where the eyes said closed
WIDER, WIDE = 12.0, 3  # a wall goes on: so many more cells to each side cost this much, until she has been there
WATER, SHORE = 15.0, 2.0  # what a cell of water costs, and one beside it: only through it when there is no dry way
SEEN_FOR = 60.0  # seconds a warning of the eyes stays on the map
PLAN_S = 0.7
PROOF_S, GOT_ON = 1.2, 2.2  # over so many seconds she must have come so many metres, or she stands
NEAR = 10.0  # metres: here her own place is not sure enough to walk without the marker
UNSEEN, KNOWN, GLANCE, ROUND = 5.0, 12.0, 1.5, 4.0  # (KNOWN: the metres told her where it is) seconds without the marker, then turned to where it should be, then once round
STEPS = [(i, k) for i in (-1, 0, 1) for k in (-1, 0, 1) if i or k]


def wrap(a: float) -> float:
    return (a + 180) % 360 - 180


def ahead(p, way: float, far: float):
    a = math.radians(way)
    return p[0] - far * math.sin(a), p[1] + far * math.cos(a)


def cell(p) -> tuple:
    return round(p[0] / CELL), round(p[1] / CELL)


class RimSearch:
    """Keep one hand on a suspected enclosure. Test an exit every few metres.

    The motion detector needs a steady camera. Finish turning before walking.
    A collision while tracing the boundary is a corner. A collision while
    probing is the expected wall, so continue along the same side.
    """

    # Allow time to rejoin the ordinary planner before the 120 s practice limit.
    BUDGET = 78.0
    SPACING = 3.2  # m along the rim before probing
    CLEARANCE = 9.0  # m of uninterrupted forward command before replanning

    def __init__(self, t, normal, side, p):
        self.anchor = p
        self.until = t + self.BUDGET
        self.normal, self.side = normal, side
        self.probing = False
        self.distance = 0.0

    def advance(self, hit, dt, p):
        if hit:
            if self.probing:
                # The two contacts tell us the tangent, even if the axes
                # of the map and the world disagree. Ignore tiny baselines.
                x, z = p[0] - self.anchor[0], p[1] - self.anchor[1]
                if math.hypot(x, z) > 1.5:
                    tangent = math.degrees(math.atan2(-x, z))
                    estimate = tangent - self.side * 90
                    self.normal += max(-45, min(45, wrap(estimate - self.normal)))
            else:
                # The last tangent ran into a wall. It may be a corner,
                # or a glancing hit on the same face. Turn out in stages.
                self.normal += self.side * 40
            self.anchor = p
            self.probing = False
            self.distance = 0.0
        else:
            self.distance += dt * SPEED
            if not self.probing and self.distance >= self.SPACING:
                self.probing = True
                self.distance = 0.0

    def heading(self):
        return self.normal if self.probing else self.normal + self.side * 100


class Navigator:
    def __init__(self, late: float = 0.0):
        self.p, self.late, self.past = (0.0, 0.0), late, deque(maxlen=60)
        self.t = self.planned = None
        self.first = None  # the marker's direction at the start
        self.error = 0.5 * ((FAR - 110.0) / 40.0) ** 2  # how badly each distance fits what was seen
        self.last_seen = (1e9, 1e9)
        self.hit, self.seen, self.walked = {}, {}, set()
        self.pace = 1.0  # her real speed as a share of SPEED, learned from the metres
        self.wet, self.shore = set(), set()  # water, from the round map
        self.unproven = []  # (when, cell): walked if she really got on
        self.maybe = set()  # beside a wall she met
        self.pressed = 0.0
        self.tried = []  # (place, way) of everything she ran into
        self.failed = {}  # (cell, step to a neighbour) -> how often it did not work: harder than any guess about cells
        self.way, self.path, self.still_since = None, [], None
        self.at, self.fixes = None, deque(maxlen=40)  # the goal's place from metres; her own places from it
        self.seen_at = self.sure_at = 0.0
        self.pits = set()  # suspected trap cells, never measured heights
        self.bumps = deque(maxlen=6)
        self.rim = None

    def goal(self):
        if self.at is not None:
            return self.at
        if self.first is None:
            return None
        return ahead((0.0, 0.0), self.first, float(FAR[int(self.error.argmin())]))

    def left(self) -> float:
        g = self.goal()
        return math.inf if g is None else math.dist(self.p, g)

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

    def _fix(self, t: float, marker: float, metres: float) -> None:
        there = ahead(self.p, marker, metres)
        if self.at is None:
            self.at = there
        me = self.at[0] - (there[0] - self.p[0]), self.at[1] - (there[1] - self.p[1])
        self.fixes.append((t, me))
        k = 0.3  # one reading is rounded to a metre
        self.p = self.p[0] + k * (me[0] - self.p[0]), self.p[1] + k * (me[1] - self.p[1])

    def _proof(self, t: float, since: float):
        """Did she get on since "w" went down? From two readings; None without them."""
        old = [q for q in self.fixes if since <= q[0] <= t - PROOF_S]
        if not old or self.fixes[-1][0] < t - 0.35 or t - old[-1][0] > 2 * PROOF_S:
            return None
        came = math.dist(old[-1][1], self.fixes[-1][1])
        if came >= GOT_ON:  # how fast she really is here: uphill and through leaves is slower
            real = came / (SPEED * (self.fixes[-1][0] - old[-1][0]))
            self.pace += 0.05 * (min(1.2, max(0.4, real)) - self.pace)
        return came >= GOT_ON

    def _wall(self, way: float, t: float, hit: bool) -> None:
        store, far = (self.hit, 1.6) if hit else (self.seen, 3.6)
        for side in (-1.0, 0.0, 1.0):
            q = cell(ahead(ahead(self.p, way, far), way + 90, side * CELL))
            if q != cell(self.p):
                store[q] = t
        if hit:
            for side in range(-1 - WIDE, 2 + WIDE):
                q = ahead(ahead(self.p, way, far), way + 90, side * CELL)
                self.maybe |= {cell(q), cell(ahead(q, way, CELL))}
            self.tried = [*self.tried[-200:], (self.p, way)]
            a = cell(self.p)
            for step in STEPS:
                if abs(wrap(math.degrees(math.atan2(-step[0], step[1])) - way)) < 50:
                    self.failed[a, step] = self.failed.get((a, step), 0) + 1

    def ground(self, yaw: float, side, up, wet) -> None:
        """What the round map shows: for every point its metres to the right and ahead of her, and whether it is water."""
        a = math.radians(yaw)
        x = self.p[0] + np.asarray(side) * math.cos(a) - np.asarray(up) * math.sin(a)
        z = self.p[1] + np.asarray(side) * math.sin(a) + np.asarray(up) * math.cos(a)
        at = np.stack([np.round(x / CELL), np.round(z / CELL)], 1).astype(int)
        shown, water = set(map(tuple, at.tolist())), set(map(tuple, at[np.asarray(wet)].tolist()))
        self.wet = (self.wet - shown) | water
        self.shore = {(i + a, k + b) for i, k in self.wet for a, b in STEPS} - self.wet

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
        if q in self.wet:
            c += WATER
        elif q in self.shore:
            c += SHORE
        if q in self.maybe and q not in self.walked:
            c += WIDER
        if q in self.seen and t - self.seen[q] < SEEN_FOR and q not in self.walked:
            c += SEEN
        # a little room to things she ran into
        c += 1.5 * any((q[0] + i, q[1] + k) in self.hit for i in (-1, 0, 1) for k in (-1, 0, 1))  # fmt: skip
        if q in self.pits:
            c += WIDER
        return c

    def _escape(self, t, yaw, hit, dt, closed):
        """Infer confinement from confirmed contacts only. Never read world height.

        A blocked view or known water ends this override. The ordinary planner
        then handles its own warnings and the costs of returning to the trap.
        """
        if self.rim is None and hit:
            self.bumps.append((t, self.p))
            nearby = [
                p
                for when, p in self.bumps
                if t - when < 25 and math.dist(self.p, p) < 16
            ]
            if len(nearby) >= 3:
                side = min(
                    (1, -1),
                    key=lambda k: self.cost(cell(ahead(self.p, yaw + 90 * k, 3)), t),
                )
                self.rim = RimSearch(t, yaw, side, self.p)
                self.pits.update(map(cell, nearby))
                self.bumps.clear()
                hit = False
                dt = 0
        if self.rim is None:
            return None
        rim = self.rim
        rim.advance(hit, dt, self.p)
        if hit:
            self.pits.add(cell(self.p))
        way = rim.heading()
        aligned = abs(wrap(way - yaw)) < 4
        if (
            t >= rim.until
            or (rim.probing and rim.distance >= rim.CLEARANCE)
            or (aligned and (closed or {}).get(0))
            or any(cell(ahead(self.p, way, d)) in self.wet for d in (1, 2))
        ):
            self.rim = self.planned = None
            return None
        return way, aligned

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

    def step(self, t: float, yaw: float, marker, moving: bool, closed=None, held: bool = True, metres=None):  # fmt: skip
        """``held``: "w" was down since the last step."""
        dt = 0.0 if self.t is None else min(0.5, t - self.t)
        self.t = t
        if held and moving is not False:
            self.past.append((t - dt, self.p))
            self.p = ahead(self.p, yaw, SPEED * self.pace * dt)
            self.unproven.append((t, cell(self.p)))
            self.still_since = None
        new = False
        if marker is not None and metres is not None:
            self._fix(t, marker, metres)
        if not held:
            self.pressed = t
        proof = self._proof(t, self.pressed) if held else None
        if proof is not None:
            moving = proof
        if moving:
            self.sure_at = t
            # the last steps of a proof may already push against something
            sure = t - (0.7 if proof else 0.0)
            self.walked |= {q for when, q in self.unproven if when <= sure}
            self.unproven = [u for u in self.unproven if u[0] > sure]
        elif moving is False:
            self.unproven = []
        if held and moving is False and self.late:
            # nothing since the last sure step is true
            back = max(self.sure_at, self.pressed) if proof is None else t - PROOF_S
            while self.past and self.past[-1][0] >= min(back, t - self.late):
                _, self.p = self.past.pop()
            if proof is not None:
                self.p = self.fixes[-1][1]
            self._wall(yaw, t, True)
            self.pressed, new = t, True  # a new try needs a new proof
        elif held and moving is False:
            self.still_since = self.still_since or t
            if t - self.still_since >= 0.4:  # she stands against something
                self._wall(yaw, t, True)
                self.still_since, new = None, True
        hit = new  # visual warnings below are not physical contact
        if marker is not None:
            self._marker(marker)
            self.seen_at = t
        for side, shut in (closed or {}).items():
            q = cell(ahead(self.p, yaw - side, 3.6))
            if shut:
                new |= q not in self.seen
                self._wall(yaw - side, t, False)
            else:
                self.seen.pop(q, None)
        if self.first is None:
            return None, False
        escape = self._escape(t, yaw, hit, dt if held else 0, closed)
        if escape is not None:
            return escape
        lost = t - self.seen_at - (KNOWN - UNSEEN if self.at and self.left() > NEAR else 0.0)
        if lost > UNSEEN + GLANCE + ROUND:
            self.seen_at = t  # not found: walk on by the own map and look again later
        elif lost > UNSEEN + GLANCE:
            return None, False
        elif lost > UNSEEN:
            g = self.goal()
            self.way = math.degrees(math.atan2(-(g[0] - self.p[0]), g[1] - self.p[1]))
            return self.way, False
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
