"""Seeded corridor mazes for the explore engine (docs/explore-engine.md): the layout only, no game needed.

A maze is a grid of cells joined by corridors. A random spanning tree (every place reachable), plus a few extra links
(loops: more than one way, needed for rerouting), always with dead ends. Rendered to blocks: corridors ``width`` wide,
walls between them, every wall side in one of a few textures so places look alike but not identical. The referee (never
the player) uses ``cells``, ``crossings``, ``dead_ends`` and ``path``.

    m = Maze(31001); m.blocks()  # [(x, z, texture)] walls to build; m.path(a, b, blocked={edge}) -> cells or None
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

Cell = Tuple[int, int]
Edge = Tuple[Cell, Cell]
TEXTURES = (
    "stone",
    "stonebrick",
    "desert_stone",
    "sandstonebrick",
    "cobble",
    "obsidianbrick",
)
STEP = ((1, 0), (-1, 0), (0, 1), (0, -1))


def edge(a: Cell, b: Cell) -> Edge:
    return (a, b) if a <= b else (b, a)


@dataclass
class Maze:
    seed: int
    cols: int = 7
    rows: int = 7
    width: int = 2  # corridor width in blocks
    wall: int = 1
    loops: float = 0.12  # share of the closed walls opened again (extra ways round)
    links: Set[Edge] = field(init=False)
    start: Cell = field(init=False)
    goal: Cell = field(init=False)

    def __post_init__(self):
        rnd = random.Random(self.seed)
        self.links = set()
        seen = {(rnd.randrange(self.cols), rnd.randrange(self.rows))}
        stack = list(seen)
        while stack:  # randomized depth-first search: long corridors, real dead ends
            c = stack[-1]
            nxt = [n for n in self._around(c) if n not in seen]
            if not nxt:
                stack.pop()
                continue
            n = rnd.choice(nxt)
            self.links.add(edge(c, n))
            seen.add(n)
            stack.append(n)
        walls = [
            edge(c, n)
            for c in self.cells()
            for n in self._around(c)
            if c < n and edge(c, n) not in self.links
        ]
        rnd.shuffle(walls)
        self.links.update(walls[: round(len(walls) * self.loops)])
        # start and goal far apart on the maze (at least half of the longest shortest path from the start)
        cells = self.cells()
        self.start = rnd.choice(cells)
        dist = self._dist(self.start)
        far = [c for c in cells if dist[c] >= 0.5 * max(dist.values())]
        self.goal = rnd.choice(far)

    # ------------------------------------------------------------------ layout
    def cells(self) -> List[Cell]:
        return [(x, y) for y in range(self.rows) for x in range(self.cols)]

    def _around(self, c: Cell) -> List[Cell]:
        return [
            (c[0] + dx, c[1] + dy)
            for dx, dy in STEP
            if 0 <= c[0] + dx < self.cols and 0 <= c[1] + dy < self.rows
        ]

    def open(self, c: Cell) -> List[Cell]:
        """The cells reachable in one corridor from c."""
        return [n for n in self._around(c) if edge(c, n) in self.links]

    @property
    def crossings(self) -> List[Cell]:
        return [c for c in self.cells() if len(self.open(c)) >= 3]

    @property
    def dead_ends(self) -> List[Cell]:
        return [c for c in self.cells() if len(self.open(c)) == 1]

    def _dist(self, a: Cell, blocked: Set[Edge] = frozenset()) -> Dict[Cell, int]:
        d, q = {a: 0}, deque([a])
        while q:
            c = q.popleft()
            for n in self.open(c):
                if n not in d and edge(c, n) not in blocked:
                    d[n] = d[c] + 1
                    q.append(n)
        return d

    def path(
        self, a: Cell, b: Cell, blocked: Set[Edge] = frozenset()
    ) -> Optional[List[Cell]]:
        """Shortest cell path (referee and teacher only), around blocked corridors; None if there is no way."""
        prev, q = {a: None}, deque([a])
        while q:
            c = q.popleft()
            if c == b:
                out = [c]
                while prev[out[-1]] is not None:
                    out.append(prev[out[-1]])
                return out[::-1]
            for n in self.open(c):
                if n not in prev and edge(c, n) not in blocked:
                    prev[n] = c
                    q.append(n)
        return None

    def reroute_edge(self) -> Optional[Edge]:
        """A corridor on the start-goal way that can be blocked while another way to the goal stays open."""
        way = self.path(self.start, self.goal) or []
        for a, b in list(zip(way, way[1:]))[len(way) // 3 :]:  # not right at the start
            if self.path(self.start, self.goal, {edge(a, b)}):
                return edge(a, b)
        return None

    def edge_to_block(self, here: Cell, walked: Set[Edge]) -> Optional[Edge]:
        """A corridor to close on the known way from here to the goal (only corridors it walked itself), never the first
        one, and only if another way to the goal stays open. None if the goal is less than 4 corridors away."""
        way = self.path(here, self.goal, self.links - walked)
        if way is None or len(way) - 1 < 4:
            return None
        steps = [edge(a, b) for a, b in zip(way, way[1:])]
        middle = len(steps) // 2
        for e in sorted(steps[1:], key=lambda e: abs(steps.index(e) - middle)):
            if self.path(here, self.goal, {e}):
                return e
        return None

    # ------------------------------------------------------------------ blocks
    @property
    def pitch(self) -> int:
        return self.width + self.wall

    def centre(self, c: Cell) -> Tuple[float, float]:
        """Centre of a cell in blocks (x, z)."""
        return (
            self.wall + c[0] * self.pitch + (self.width - 1) / 2,
            self.wall + c[1] * self.pitch + (self.width - 1) / 2,
        )

    def size(self) -> Tuple[int, int]:
        return (self.cols * self.pitch + self.wall, self.rows * self.pitch + self.wall)

    def edge_blocks(self, e: Edge) -> List[Tuple[int, int]]:
        """The wall blocks between two joined cells: placing them blocks that corridor."""
        (ax, az), (bx, bz) = e
        if az == bz:  # joined left-right: the wall line at the right side of a
            x = self.wall + ax * self.pitch + self.width
            return [(x, self.wall + az * self.pitch + k) for k in range(self.width)]
        z = self.wall + az * self.pitch + self.width
        return [(self.wall + ax * self.pitch + k, z) for k in range(self.width)]

    def blocks(self) -> List[Tuple[int, int, str]]:
        """Every wall block (x, z, texture); textures change every few blocks so places are alike but not equal."""
        w, h = self.size()
        free = set()
        for c in self.cells():
            x0, z0 = self.wall + c[0] * self.pitch, self.wall + c[1] * self.pitch
            free.update(
                (x0 + i, z0 + j) for i in range(self.width) for j in range(self.width)
            )
        for e in self.links:
            free.update(self.edge_blocks(e))
        out = []
        for x in range(w):
            for z in range(h):
                if (x, z) not in free:
                    k = (self.seed * 7919 + (x // 4) * 31 + (z // 4) * 17) % len(
                        TEXTURES
                    )
                    out.append((x, z, TEXTURES[k]))
        return out

    def marks(self, share: float = 0.10) -> List[Tuple[int, int, str]]:
        """Coloured blocks at eye height in some walls (x, z, node): landmarks, but only a few kinds, so they repeat."""
        rnd = random.Random(self.seed + 1)
        kinds = (
            "wool:red",
            "wool:blue",
            "wool:yellow",
            "wool:green",
            "default:bookshelf",
            "default:goldblock",
        )
        walls = [(x, z) for x, z, _t in self.blocks()]
        return [
            (x, z, rnd.choice(kinds))
            for x, z in rnd.sample(walls, round(len(walls) * share))
        ]
