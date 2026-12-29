"""What is around her: walked, open, unknown, perhaps closed, closed, water. And the short way through it to where she wants to go. Offline experiment, no keys, nothing in the game uses it.

    m = LocalMap()
    way = m.way(pos, target, visited, walls, seen_ways, water, way)     # the compass way to walk now, or None: nothing to say, keep today's choice

It learns from what the explorer has anyway: her steps, the walls she met (detect.Blocked), what the way eyes said (place, way, closed), and water on the small map. All in map pixels, north up."""

from __future__ import annotations

import heapq
import math

import numpy as np

CELL = 3.0  # map pixels
REACH = 60.0  # the window it plans in, to every side
SEES = 8.0  # the eyes speak about this many pixels ahead (rocky/climb_land.py)
COST = {"walked": 1.0, "open": 1.2, "unknown": 1.6, "perhaps": 9.0, "closed": 40.0}
AHEAD = 9.0  # she walks to the point of the way this far on
HOLD = 1.25  # the way she is on is kept while it costs at most this much more: no swinging left and right


class LocalMap:
    def __init__(self):
        self.walked, self.closed, self.said = set(), {}, {}
        self.n = {"steps": 0, "walls": 0, "said": 0}
        self.last = None
        self.count = {"asked": 0, "kept": 0, "planned": 0, "no_way": 0}

    @staticmethod
    def cell(p) -> tuple:
        return int(math.floor(p[0] / CELL)), int(math.floor(p[1] / CELL))

    def _ray(self, pos, way, start, end, wide=0.0) -> set:
        a = math.radians(way)
        d, side = (
            np.array([math.sin(a), -math.cos(a)]),
            np.array([math.cos(a), math.sin(a)]),
        )
        return {
            self.cell(np.asarray(pos, float) + d * k + side * s)
            for k in np.arange(start, end + 0.1, CELL / 2)
            for s in np.arange(-wide, wide + 0.1, CELL / 2)
        }

    def learn(self, visited, walls, seen) -> None:
        for name, rows in (("steps", visited), ("walls", walls), ("said", seen)):
            if len(rows) < self.n[name]:  # the explorer began its map again
                self.__init__()
        for p in visited[self.n["steps"] :]:
            a = (
                self.last
                if self.last is not None
                and np.hypot(*(np.asarray(p, float) - self.last)) < 12
                else np.asarray(p, float)
            )
            for k in np.linspace(0, 1, 5):
                self.walked.add(self.cell(a + (np.asarray(p, float) - a) * k))
            self.last = np.asarray(p, float)
        for p, way in walls[self.n["walls"] :]:
            for c in self._ray(p, way, 3.0, 9.0, 4.5):
                self.closed[c] = self.closed.get(c, 0) + 1
        for p, way, shut in seen[self.n["said"] :]:
            for c in self._ray(p, way, 3.0 if shut else 1.5, SEES, 1.5):
                self.said[c] = 0.7 * self.said.get(c, 0.0) + (1.0 if shut else -1.0)
        self.n = {"steps": len(visited), "walls": len(walls), "said": len(seen)}

    def cost(self, c) -> float:
        if c in self.walked:  # she stood there: whatever anybody says, it is open
            return COST["walked"]
        if c in self.closed:
            return COST["closed"]
        s = self.said.get(c)
        if s is None:
            return COST["unknown"]
        return (
            COST["perhaps"]
            if s > 0.5
            else COST["open"]
            if s < -0.5
            else COST["unknown"]
        )

    def _along(self, pos, way, water, far) -> float:
        """Mean cost of walking straight on for ``far`` pixels."""
        cs = self._ray(pos, way, 1.5, far)
        return (
            math.inf
            if any(water(c) for c in cs)
            else float(np.mean([self.cost(c) for c in cs]))
        )

    def way(
        self, pos, target, visited, walls, seen, water=lambda _c: False, now_way=None
    ):
        self.learn(visited, walls, seen)
        self.count["asked"] += 1
        if target is None:
            return None
        pos, target = np.asarray(pos, float), np.asarray(target, float)
        far = float(np.hypot(*(target - pos)))
        if far < CELL:
            return None
        start, half = self.cell(pos), int(REACH / CELL)
        best, back, heap = {start: 0.0}, {}, [(0.0, start)]
        end, end_score = None, math.inf
        while heap:
            d, c = heapq.heappop(heap)
            if d > best[c] or d >= end_score:
                continue
            here = (np.array(c) + 0.5) * CELL
            left = float(np.hypot(*(target - here)))
            edge = max(abs(c[0] - start[0]), abs(c[1] - start[1])) >= half
            if (
                (left <= 1.5 * CELL or edge) and d + 1.3 * left < end_score
            ):  # beyond the window: straight, over ground like the open and the unknown
                end, end_score = c, d + 1.3 * left
            if edge:
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if (
                        n == c
                        or water(n)
                        or (dx and dy and (water((n[0], c[1])) or water((c[0], n[1]))))
                    ):  # no cutting of corners
                        continue
                    nd = d + self.cost(n) * CELL * math.hypot(dx, dy)
                    if nd < best.get(n, math.inf):
                        best[n], back[n] = nd, c
                        heapq.heappush(heap, (nd, n))
        if end is None:
            self.count["no_way"] += 1
            return None
        path = [end]
        while path[-1] in back:
            path.append(back[path[-1]])
        path = path[::-1]
        points = [(np.array(c) + 0.5) * CELL for c in path[1:]] or [target]

        def wet(p) -> bool:
            """Does the straight line there touch water? Looked at every quarter pixel, along the whole degree she will walk."""
            a = math.radians(
                round(math.degrees(math.atan2(p[0] - pos[0], -(p[1] - pos[1]))))
            )
            d = np.array([math.sin(a), -math.cos(a)])
            return any(
                water(c)
                for c in {
                    self.cell(pos + d * k)
                    for k in np.arange(
                        0, max(4.0, float(np.hypot(*(p - pos)))) + 0.1, 0.25
                    )
                }
                - {start}
            )

        to = None
        for p in (
            points
        ):  # as far along the way as she can walk straight without cutting a corner
            far_on = float(np.hypot(*(p - pos)))
            if far_on > AHEAD:
                break
            ray = self._ray(
                pos,
                math.degrees(math.atan2(p[0] - pos[0], -(p[1] - pos[1]))),
                1.0,
                far_on,
            )
            if not wet(p) and not any(
                self.cost(c) >= COST["perhaps"] for c in ray - {start}
            ):
                to = p
        if (
            to is None
        ):  # the first step itself: over a wall or a doubt when there is no better way, over water never
            if wet(points[0]):
                self.count["no_way"] += 1
                return None
            to = points[0]
        new = round(math.degrees(math.atan2(to[0] - pos[0], -(to[1] - pos[1])))) % 360
        if now_way is not None:
            aim = math.degrees(math.atan2(target[0] - pos[0], -(target[1] - pos[1])))
            if abs((now_way - aim + 180) % 360 - 180) <= 70 and self._along(
                pos, now_way, water, AHEAD
            ) <= HOLD * self._along(pos, new, water, AHEAD):
                self.count["kept"] += 1
                return round(now_way) % 360
        self.count["planned"] += 1
        return new


def on_small_map(crop_water, pos):
    """Is there water at this cell? From the small map's own water pixels (192 x 192, she stands in the middle)."""
    pos = np.asarray(pos, float)

    def water(c) -> bool:
        x, y = ((np.array(c) + 0.5) * CELL - pos + 96).astype(int)
        return bool(0 <= x < 192 and 0 <= y < 192 and crop_water[y, x])

    return water
