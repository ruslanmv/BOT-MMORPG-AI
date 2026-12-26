"""Getting around: shortest paths around walls and monsters, waypoints in order, and noticing when we are stuck."""

from __future__ import annotations

from collections import deque
from typing import Iterable, List, Optional, Sequence, Tuple

Cell = Tuple[int, int]
DIRS = {
    (-1, 0): 0,
    (1, 0): 1,
    (0, -1): 2,
    (0, 1): 3,
}  # world action ids up/down/left/right


def path(
    size: int, blocked: Iterable[Cell], start: Cell, goal: Cell
) -> Optional[List[Cell]]:
    """Shortest path (start excluded) on the grid, or None."""
    blocked = set(blocked) - {goal}
    prev = {start: None}
    q = deque([start])
    while q:
        c = q.popleft()
        if c == goal:
            out = []
            while c != start:
                out.append(c)
                c = prev[c]
            return out[::-1]
        for d in DIRS:
            n = (c[0] + d[0], c[1] + d[1])
            if (
                0 <= n[0] < size
                and 0 <= n[1] < size
                and n not in blocked
                and n not in prev
            ):
                prev[n] = c
                q.append(n)
    return None


def step_towards(
    size: int, blocked: Iterable[Cell], start: Cell, goal: Cell
) -> Optional[int]:
    p = path(size, blocked, start, goal)
    if not p:
        return None
    return DIRS[(p[0][0] - start[0], p[0][1] - start[1])]


class Waypoints:
    """Points to visit in order; ``current`` is the next one."""

    def __init__(self, points: Sequence[Cell]):
        self.points, self.i = list(points), 0

    @property
    def current(self) -> Optional[Cell]:
        return self.points[self.i] if self.i < len(self.points) else None

    def update(self, here: Cell) -> bool:
        if self.current is not None and here == self.current:
            self.i += 1
            return True
        return False


class StuckDetector:
    """Stuck = the picture hardly changes for ``patience`` decisions while we try to move."""

    def __init__(self, patience: int = 6, tol: float = 0.002):
        self.patience, self.tol, self.last, self.same = patience, tol, None, 0

    def update(self, frame) -> bool:
        import numpy as np

        small = np.asarray(frame)[::2, ::2].astype(np.int16)
        if self.last is not None and (np.abs(small - self.last) > 8).mean() < self.tol:
            self.same += 1
        else:
            self.same = 0
        self.last = small
        return self.same >= self.patience

    def reset(self) -> None:
        self.last, self.same = None, 0
