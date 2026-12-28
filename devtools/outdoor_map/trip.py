"""EXPERIMENT, NOT BETTER, NOT USED (2026-12-27): against the explorer's own choice on 6 made-up maps (trip_bench.py) it
walked more squares on 2 of 6 and explored more on 1 of 6, and locked itself in on two. Kept as a record.

Remember the whole map and plan the way: every minimap picture is drawn into one big map of land, road and water;
the next trip goes to the edge of the known land that gives the most new ground for the least walking, around water,
walls and rocks. Pure numbers in, one compass way out: no keys, no game, no AI model.

    trip = Trip()
    trip.see(pos, road, water, inside)     # masks of explore_live.colours(crop), at the place of memory.Localizer
    trip.visit(pos); trip.block(pos, way)  # walked here; a wall or a rock that way
    way = trip.way(pos)                    # compass degrees for the next step, or None: nothing left to explore
"""

from __future__ import annotations

import heapq
import math

import numpy as np

CELL = 4  # minimap pixels a square
LAND, ROAD, WATER = 1, 2, 3  # 0 = never seen
MIDDLE = 96  # the player's place in the 192x192 minimap cut-out


class Trip:
    def __init__(self, new_around: float = 28.0, half: int = 160):
        self.kind = np.zeros((2 * half, 2 * half), np.uint8)
        self.been = np.zeros_like(
            self.kind, bool
        )  # so near that its surroundings count as explored
        self.shut = np.zeros_like(self.kind, np.uint8)  # walls and rocks met here
        self.half, self.around = half, new_around
        self.goal, self.path = None, []

    def cell(self, pos) -> tuple:
        """(row, column) of a map place."""
        return int(math.floor(pos[1] / CELL)) + self.half, int(
            math.floor(pos[0] / CELL)
        ) + self.half

    def _in(self, r, c) -> bool:
        return 1 <= r < 2 * self.half - 1 and 1 <= c < 2 * self.half - 1

    def see(self, pos, road, water, inside) -> None:
        """Draw one minimap picture. Water wins over land (the safe side); a road wins over plain land."""
        ys, xs = np.nonzero(inside)
        r = np.floor((pos[1] + ys - MIDDLE) / CELL).astype(int) + self.half
        c = np.floor((pos[0] + xs - MIDDLE) / CELL).astype(int) + self.half
        ok = (r >= 0) & (r < 2 * self.half) & (c >= 0) & (c < 2 * self.half)
        r, c, ys, xs = r[ok], c[ok], ys[ok], xs[ok]
        size = 2 * self.half
        flat = r * size + c
        n = np.bincount(flat, minlength=size * size)
        wet = np.bincount(flat, water[ys, xs], size * size)
        way = np.bincount(flat, road[ys, xs], size * size)
        seen = n >= CELL * CELL // 2
        new = np.where(wet > 0.3 * n, WATER, np.where(way > 0.3 * n, ROAD, LAND))
        k = self.kind.reshape(-1)
        k[seen] = new[seen]

    def visit(self, pos) -> None:
        r0, c0 = self.cell(pos)
        k = int(self.around / CELL)
        rr, cc = np.mgrid[-k : k + 1, -k : k + 1]
        near = np.hypot(rr, cc) <= k
        r, c = (
            (r0 + rr[near]).clip(0, 2 * self.half - 1),
            (c0 + cc[near]).clip(0, 2 * self.half - 1),
        )
        self.been[r, c] = True

    def block(self, pos, way: float, far: float = 10.0) -> None:
        """A wall or a rock: do not plan through this place again."""
        a = math.radians(way)
        r, c = self.cell((pos[0] + far * math.sin(a), pos[1] - far * math.cos(a)))
        if self._in(r, c):
            self.shut[r - 1 : r + 2, c - 1 : c + 2] = 1
        r, c = self.cell(pos)
        self.shut[r, c] = 0  # never lock ourselves in
        self.goal = None

    def _costs(self) -> np.ndarray:
        """Price of a square: road cheap, land normal, next to water dear; water, walls and the unknown are shut."""
        wet = self.kind == WATER
        shore = wet.copy()
        for dr, dc in (
            (1, 0),
            (-1, 0),
            (0, 1),
            (0, -1),
            (1, 1),
            (1, -1),
            (-1, 1),
            (-1, -1),
        ):
            shore |= np.roll(wet, (dr, dc), (0, 1))
        cost = np.where(self.kind == ROAD, 0.7, 1.0) + 6.0 * shore
        cost[wet | (self.kind == 0) | (self.shut > 0)] = np.inf
        return cost

    def plan(self, pos) -> bool:
        """Find the best goal and the way there. False: every place that can be reached is known."""
        start = self.cell(pos)
        cost = self._costs()
        dist, back = {start: 0.0}, {}
        heap, best = [(0.0, start)], None
        fresh = ~self.been
        while heap:
            d, at = heapq.heappop(heap)
            if d > dist[at]:
                continue
            if best is not None and d > best[0] + 60:
                break  # everything further away costs too much
            r, c = at
            if fresh[r, c] and at != start:
                gain = min(
                    40, int(fresh[max(0, r - 4) : r + 5, max(0, c - 4) : c + 5].sum())
                )
                price = (
                    d - 0.5 * gain
                )  # one more square walked is worth two new squares
                if best is None or price < best[0]:
                    best = (price, at)
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    n = (r + dr, c + dc)
                    if (dr or dc) and self._in(*n) and cost[n] < np.inf:
                        if (
                            dr
                            and dc
                            and not (
                                cost[r, c + dc] < np.inf and cost[r + dr, c] < np.inf
                            )
                        ):
                            continue  # not between two corners
                        nd = d + cost[n] * (1.4142 if dr and dc else 1.0)
                        if nd < dist.get(n, np.inf):
                            dist[n], back[n] = nd, at
                            heapq.heappush(heap, (nd, n))
        if best is None:
            self.goal, self.path = None, []
            return False
        at, path = best[1], []
        while at != start:
            path.append(at)
            at = back[at]
        self.goal, self.path = best[1], path[::-1]
        return True

    def way(self, pos, look: float = 24.0):
        """Compass way of the next step: along the planned way, as far as a straight line stays on good ground."""
        r, c = self.cell(pos)
        if self.goal is None or self.been[self.goal] or not self._near_path(r, c):
            if not self.plan(pos):
                self.shut[:] = (
                    0  # a remembered rock may have closed the only way: forget them and look once more
                )
                if not self.plan(pos):
                    return None
        i = min(
            range(len(self.path)),
            key=lambda k: math.hypot(self.path[k][0] - r, self.path[k][1] - c),
        )
        self.path = self.path[i:]
        cost, aim = self._costs(), self.path[0]
        for q in self.path[: int(look / CELL) + 1]:
            if not self._free(cost, (r, c), q):
                break
            aim = q
        dy = (aim[0] - self.half + 0.5) * CELL - pos[1]
        dx = (aim[1] - self.half + 0.5) * CELL - pos[0]
        return math.degrees(math.atan2(dx, -dy)) % 360

    def _near_path(self, r, c) -> bool:
        return (
            bool(self.path)
            and min(math.hypot(p[0] - r, p[1] - c) for p in self.path) <= 4
        )

    @staticmethod
    def _free(cost, a, b) -> bool:
        n = max(abs(a[0] - b[0]), abs(a[1] - b[1]), 1)
        return all(cost[round(a[0] + (b[0] - a[0]) * k / n), round(a[1] + (b[1] - a[1]) * k / n)] < 5 for k in range(1, n + 1))  # fmt: skip
