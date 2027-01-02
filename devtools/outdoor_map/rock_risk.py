"""Offline minimap experiment. No input, screen or live explorer dependencies.

The public position arguments are minimap pixels, north up. Sensor views
map *cell indices* to (rock, edge) booleans. A None component is unknown.
"""

from __future__ import annotations

import heapq
import json
import math
from dataclasses import dataclass
from pathlib import Path

from detect import Blocked

CELL = 8
WALK = CELL / 2.0  # seconds per cardinal step at 2 minimap pixels/s
BUMP, FALL = 10.0, 360.0  # lost time for a bump, one whole attempt for a fall
MOVES = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
# Rough coverage of the practice rectangles, allowing for overlap.
PRIOR = (0.12, 0.06)


def cell(pos):
    return tuple(math.floor(x / CELL + 0.5) for x in pos)


def pixels(q):
    return q[0] * CELL, q[1] * CELL


@dataclass(frozen=True)
class Rates:
    found: float
    false_alarm: float

    def __post_init__(self):
        if not 0 < self.false_alarm < self.found < 1:
            raise ValueError("need informative, finite sensor rates")

    def evidence(self, answer):
        if answer is None:
            return 0.0
        if answer:
            return math.log(self.found / self.false_alarm)
        return math.log((1 - self.found) / (1 - self.false_alarm))


class RiskMap(Blocked):
    """Keep Blocked's directional collision memory and add area-local cell odds."""

    def __init__(self, area, rates):
        super().__init__()
        self.area, self.rates = area, rates
        self.views = {}  # destination -> observing cell -> (rock, edge)
        self.walked, self.contacts, self.prob = set(), set(), {}

    def observe(self, pos, view):
        origin = cell(pos)
        self.walked.add(origin)
        self.contacts.discard(origin)
        self.prob[origin] = (0.0, 0.0)
        for q, answer in view.items():
            if q in self.walked or q in self.contacts:
                continue
            looks = self.views.setdefault(q, {})
            if origin in looks:
                # A missing channel can be filled, but never count a second
                # answer from the same observation cell for the same channel.
                old = looks[origin]
                answer = tuple(a if a is not None else b for a, b in zip(old, answer))
                if answer == old:
                    continue
            if all(a is None for a in answer):
                continue
            looks[origin] = answer
            self.prob[q] = self._estimate(looks.values())

    def _estimate(self, looks):
        def probability(i, prior):
            odds = math.log(prior / (1 - prior))
            odds += sum(self.rates.evidence(v[i]) for v in looks)
            return 1 / (1 + math.exp(-max(-30, min(30, odds))))

        return probability(0, PRIOR[0]), probability(1, PRIOR[1])

    def add(self, pos, way_deg, bump=False):
        super().add(pos, way_deg, bump)
        if bump:
            x, y = cell(pos)
            dx, dy = MOVES[round(way_deg / 45) % 8]
            q = x + dx, y + dy
            # A missed step into previously walked ground can be a bad
            # approach. Retain the directional failure without erasing the trail.
            # A diagonal bump may come from either corner cell, so it only
            # proves that this direction fails, not that the target is a wall.
            if q not in self.walked and not (dx and dy):
                self.contacts.add(q)
                self.prob[q] = (1.0, 0.0)

    def save(self, path):
        data = dict(
            area=self.area,
            cell=CELL,
            walked=sorted(self.walked),
            walls=[
                (p.tolist(), w, i in self.bumps) for i, (p, w) in enumerate(self.walls)
            ],
            views=[(q, list(v.items())) for q, v in self.views.items()],
        )
        Path(path).write_text(json.dumps(data, allow_nan=False), encoding="utf-8")

    @classmethod
    def load(cls, path, area, rates):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data["area"] != area or data["cell"] != CELL:
            raise ValueError("different minimap frame")
        out = cls(area, rates)
        for q in data["walked"]:
            out.observe(pixels(q), {})
        for q, looks in data["views"]:
            for origin, pair in looks:
                out.observe(pixels(origin), {tuple(q): tuple(pair)})
        for args in data["walls"]:
            out.add(*args)
        return out


@dataclass(frozen=True)
class Step:
    way: int
    destination: tuple
    brake: bool


def plan(memory, start, goal, heading, view, *, risk=False):
    """Return one step of an eight-neighbour A* path. Replan from the next fix.

    Blocked sees the current warnings and remembers hits. A also keeps
    independent evidence between looks. B prices uncertainty in seconds.
    """
    src, dst = cell(start), cell(goal)
    learned = isinstance(memory, RiskMap)
    if risk and not learned:
        raise ValueError("risk scoring needs a certainty map")
    if learned:
        memory.observe(start, view)
    if src == dst:
        return None
    costs, doubtful, edges = {}, set(), set()
    excluded = memory.contacts.copy() if learned else set()
    for q, (wall, edge) in (memory.prob if learned else view).items():
        wall, edge = wall or 0, edge or 0
        current = view.get(q, (False, False))
        if learned and q in memory.walked:
            costs[q] = 0.0
            continue
        if wall >= 0.2 or edge >= 0.10 or any(current):
            doubtful.add(q)
        if edge >= 0.10 or current[1]:
            edges.add(q)
        if learned and max(wall, edge) >= 0.95:
            # A detour can cost more than a bump. Still avoid a wall or
            # hole confirmed from two places, even when the detour is long.
            if any(
                sum(v[i] is True for v in memory.views.get(q, {}).values()) >= 2
                for i, p in enumerate((wall, edge))
                if p >= 0.95
            ):
                excluded.add(q)
        if risk:
            costs[q] = wall * BUMP + edge * FALL
        else:
            costs[q] = BUMP * (wall >= 0.5) + FALL * (edge >= 0.5)
    unknown = PRIOR[0] * BUMP + PRIOR[1] * FALL if risk else 0
    if dst in excluded:
        return None
    # Only cells near real contacts need the full directional Blocked check.
    radius = math.ceil(memory.near_px / CELL)
    nearby = set()
    for pos, _ in memory.walls:
        x, y = cell(pos)
        nearby.update(
            (i, j)
            for i in range(x - radius, x + radius + 1)
            for j in range(y - radius, y + radius + 1)
        )
    danger = any(math.dist(q, src) <= 1.5 for q in edges)

    # Every step closer to the goal than any measured cell is on unknown
    # ground. Count this unavoidable cost to keep A* bounded on long routes.
    def distance(q):
        return max(abs(q[0] - dst[0]), abs(q[1] - dst[1]))

    tail = min(map(distance, costs), default=0) if risk else 0

    def estimate(q):
        a, b = sorted((abs(q[0] - dst[0]), abs(q[1] - dst[1])))
        return WALK * (b + (math.sqrt(2) - 1) * a) + unknown * min(tail, b)

    # Bound work on disconnected maps. No route means hold position.
    todo, best = [(estimate(src), 0.0, src, None)], {src: 0.0}
    while todo and len(best) <= 4096:
        _, cost, at, first = heapq.heappop(todo)
        if cost > best[at]:
            continue
        if at == dst:
            return first
        x, y = at
        for i, (dx, dy) in enumerate(MOVES):
            q = x + dx, y + dy
            if q in excluded or (
                dx and dy and ((x + dx, y) in doubtful or (x, y + dy) in doubtful)
            ):
                continue
            new = (
                cost + WALK * (math.sqrt(2) if dx and dy else 1) + costs.get(q, unknown)
            )
            if new >= best.get(q, math.inf):
                continue
            way = i * 45
            if at in nearby and memory.blocked(pixels(at), way):
                continue
            step = first or Step(way, pixels(q), danger and way != heading)
            best[q] = new
            heapq.heappush(todo, (new + estimate(q), new, q, step))
    return None
