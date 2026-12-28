"""Walk a drawn line instead of exploring (owner, 2026-12-28: "Mondstadt to the Thousand Winds Temple"). Pure numbers: no keys, no game.

A route file: {"name", "points": [[x, y], ...], "checkpoints": [index, ...], "scale": minimap pixels per point pixel, "frame"}.
North is up in both maps. ``frame`` "start" (default): the first point is where she stands when the run begins. "map": the points
are places of the explorer's saved map, for example recorded on a walk of the owner; then ``scale`` is 1.

    route = Route.load(file); route.begin(pos)      # at the first look
    target = route.target(now, pos)                 # where to walk now; None: arrived
    route.report()                                  # checkpoints in order, how far off the line, how far along it
"""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path

import numpy as np

LOOK_PX, FAR_LOOK_PX = (
    18.0,
    55.0,
)  # aim so far ahead on the line; further when she hangs somewhere
AT_PX = 9.0  # so near counts as "at the checkpoint"
WINDOW_PX = 70.0  # a line can pass itself: progress is only searched so far ahead
HANGS_S = 15.0
CELL_PX, REACH_PX, ROCK_PX, AHEAD_PX = (
    3.0,
    75.0,
    9.0,
    45.0,
)  # the plan around rocks: grid, its half width, a rock's size


def rocks_of(walls) -> list:
    """Where the rocks are: a bit ahead of each place she was stopped at, the way she walked (detect.Blocked)."""
    a = [(p, math.radians(w)) for p, w in walls.walls]
    return [p + 0.8 * ROCK_PX * np.array([math.sin(w), -math.cos(w)]) for p, w in a]


def around(pos, goal, rocks, line=None, walked=()):
    """The next aim on the shortest way from ``pos`` to ``goal`` past the ``rocks`` (their middles), or None: no way known.
    Where she has ``walked`` is free, whatever a rock's guessed size says. Close to a rock costs more; far from the ``line`` costs a little, so she comes back to it."""
    pos, goal = np.asarray(pos, float), np.asarray(goal, float)
    n = int(2 * REACH_PX / CELL_PX) + 1
    axis = (np.arange(n) - n // 2) * CELL_PX
    gx, gy = np.meshgrid(pos[0] + axis, pos[1] + axis)
    cost = np.ones((n, n))
    if line is not None and len(line):
        d = np.min([np.hypot(gx - x, gy - y) for x, y in line], axis=0)
        cost += 0.03 * d
    if len(rocks):
        d = np.min([np.hypot(gx - x, gy - y) for x, y in rocks], axis=0)
        cost += 3.0 * (d < ROCK_PX + 4)
        cost[d < ROCK_PX] = np.inf
        if len(walked):
            d = np.min([np.hypot(gx - x, gy - y) for x, y in walked], axis=0)
            cost[(d < 3.5) & ~np.isfinite(cost)] = 2.0
    start = (n // 2, n // 2)
    end = tuple(int(np.clip(round((goal[i] - pos[i]) / CELL_PX) + n // 2, 0, n - 1)) for i in (1, 0))  # fmt: skip
    cost[start] = 1.0
    if not np.isfinite(cost[end]):  # a rock on the goal: the free place next to it
        free = np.argwhere(np.isfinite(cost))
        end = tuple(int(v) for v in free[np.argmin(np.hypot(*(free - end).T))])
    # out of a rock she touches: its cells are dear, not shut, right around her
    near = np.hypot(gx - pos[0], gy - pos[1]) < ROCK_PX
    cost[near & ~np.isfinite(cost)] = 8.0
    best, back, heap = {start: 0.0}, {}, [(0.0, start)]
    while heap:
        c, at = heapq.heappop(heap)
        if at == end:
            break
        if c > best[at]:
            continue
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                q = (at[0] + dy, at[1] + dx)
                if not (dy or dx) or not (0 <= q[0] < n and 0 <= q[1] < n):
                    continue
                new = c + cost[q] * math.hypot(dy, dx)
                if new < best.get(q, np.inf):
                    best[q], back[q] = new, at
                    heapq.heappush(heap, (new, q))
    if end not in best:
        return None
    way = [end]
    while way[-1] != start:
        way.append(back[way[-1]])
    q = way[max(0, len(way) - 1 - 4)]  # about 12 to 17 pixels on
    return np.array([gx[q], gy[q]])


class Route:
    def __init__(self, points, checkpoints=None, scale=1.0, frame="start", name=""):
        p = np.asarray(points, float) * float(scale)
        if p.ndim != 2 or p.shape[1] != 2 or len(p) < 2 or not np.isfinite(p).all():
            raise ValueError("a route needs two points or more, each [x, y]")
        if frame not in ("start", "map"):
            raise ValueError("frame: start or map")
        step = np.hypot(*np.diff(p, axis=0).T)
        if (step == 0).any():
            raise ValueError("the same point twice in a row")
        marks = list(checkpoints) if checkpoints else [len(p) - 1]
        if marks != sorted(set(marks)) or marks[0] < 0 or marks[-1] != len(p) - 1:
            raise ValueError("checkpoints: rising point numbers, the last one is the end")  # fmt: skip
        self.p, self.name, self.frame, self.marks = p, name, frame, marks
        self.along = np.concatenate([[0.0], np.cumsum(step)])
        self.at, self.off, self.worst, self.best_at = 0.0, 0.0, 0.0, None
        self.trail = []
        self.reached, self.arrived, self.hung, self.around = [], False, 0, 0

    @classmethod
    def load(cls, file) -> "Route":
        d = json.loads(Path(file).read_text(encoding="utf-8"))
        return cls(d["points"], d.get("checkpoints"), d.get("scale", 1.0), d.get("frame", "start"), d.get("name", ""))  # fmt: skip

    def begin(self, pos) -> None:
        if self.frame == "start":
            self.p = self.p - self.p[0] + np.asarray(pos, float)

    def place(self, s: float):
        """The place on the line, ``s`` pixels from its start."""
        return np.array([np.interp(s, self.along, self.p[:, i]) for i in (0, 1)])

    def _nearest(self, pos) -> tuple:
        """(how far along, how far off), searched a little behind and ahead of where she was."""
        lo, hi, best = self.at - WINDOW_PX / 3, self.at + WINDOW_PX, None
        for i in range(len(self.p) - 1):
            a, b = max(lo, self.along[i]), min(hi, self.along[i + 1])
            if a > b:
                continue
            u = (self.p[i + 1] - self.p[i]) / (self.along[i + 1] - self.along[i])
            s = float(np.clip(self.along[i] + (pos - self.p[i]) @ u, a, b))
            d = float(np.hypot(*(pos - self.place(s))))
            if best is None or d < best[1] - 1e-9:
                best = (s, d)
        return best

    def target(self, now: float, pos, rocks=()):
        """``rocks``: places she could not walk through (``rocks_of``)."""
        pos = np.asarray(pos, float)
        if self.arrived:
            return None
        if not self.trail or np.hypot(*(pos - self.trail[-1])) >= 2.0:
            self.trail.append(pos)
        self.at, self.off = self._nearest(pos)
        self.worst = max(self.worst, self.off)
        if self.best_at is None or self.at > self.best_at[1] + 3:
            self.best_at, self.hung = (now, self.at), 0
        # only the next checkpoint counts, so none can be skipped
        while len(self.reached) < len(self.marks):
            i = self.marks[len(self.reached)]
            if np.hypot(*(pos - self.p[i])) > AT_PX or self.at < self.along[i] - 2 * AT_PX:  # fmt: skip
                break
            self.reached.append({"checkpoint": len(self.reached) + 1, "t": round(now, 1)})  # fmt: skip
        if len(self.reached) == len(self.marks):
            self.arrived = True
            return None
        hangs = now - self.best_at[0] > HANGS_S
        self.hung = max(self.hung, round(now - self.best_at[0]))
        # never aim past a checkpoint that was not reached yet
        goal = self.along[self.marks[len(self.reached)]]
        if self.at > goal:  # walked past it: back to it
            self.at = goal
        rocks = [q for q in rocks if np.hypot(*(np.asarray(q) - pos)) < REACH_PX]
        if rocks:
            ahead = [self.place(s) for s in np.arange(self.at, min(self.at + AHEAD_PX, goal) + 1, 3.0)]  # fmt: skip
            touch = min(np.hypot(*(p - q)) for p in ahead for q in rocks)
            if touch < ROCK_PX + 2 or self.off > ROCK_PX:
                past = self.place(min(self.at + AHEAD_PX, goal))
                trail = [
                    q for q in self.trail[-400:] if np.hypot(*(q - pos)) < REACH_PX
                ]
                aim = around(pos, past, rocks, ahead, trail)
                if aim is not None:
                    self.around += 1
                    return aim
        return self.place(min(self.at + (FAR_LOOK_PX if hangs else LOOK_PX), goal))

    def report(self) -> dict:
        return {
            "name": self.name,
            "arrived": self.arrived,
            "checkpoints": f"{len(self.reached)}/{len(self.marks)}",
            "reached": self.reached,
            "along_share": round(self.at / self.along[-1], 3),
            "worst_off_px": round(self.worst, 1),
            "looks_around_rocks": self.around,
            "length_px": round(float(self.along[-1])),
        }
