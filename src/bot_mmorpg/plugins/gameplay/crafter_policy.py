"""Small visual policy for the stock 64x64 Crafter view. No simulator imports."""

from __future__ import annotations

from collections import Counter, deque

import numpy as np

CLASSES = ("blocked", "open", "tree")
SCHEMA = "crafter-tiles.v1"
# Move IDs in Crafter 1.8.3, in (row, column) order. Zero is a no-op.
MOVES = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))
CENTER = (3, 4)
FEATURES = 21
LIMIT = 300


def features(obs):
    """63 visible map cells. Exclude the two inventory rows and spare border."""
    if obs.shape != (64, 64, 3) or obs.dtype != np.uint8:
        raise ValueError("Expected a 64 by 64 RGB frame of bytes")
    tiles = obs[:49, :63].reshape(7, 7, 9, 7, 3).transpose(0, 2, 1, 3, 4)
    rgb = tiles.reshape(63, 7, 7, 3).astype(np.float32) / 255
    gray = rgb.mean(axis=3)
    return np.column_stack(
        (
            rgb.mean(axis=(1, 2)),
            rgb.std(axis=(1, 2)),
            gray.mean(axis=1),
            gray.mean(axis=2),
            np.ones(63),
        )
    )


def recipe(wood, previous_wood, last):
    """Shared with the blind baseline. Confirm the table actually consumed wood."""
    if last == 8 and previous_wood - wood == 2 and wood >= 1:
        return 11
    if wood >= 3 and last != 8:
        return 8
    return None


class Policy:
    """One instance per episode. Predict terrain, then replan after each action."""

    def __init__(self, weights):
        if not isinstance(weights, dict) or set(weights) != {
            "schema",
            "classes",
            "coef",
        }:
            raise ValueError("Expected a Crafter tile checkpoint")
        if weights["schema"] != SCHEMA or weights["classes"] != list(CLASSES):
            raise ValueError("Invalid Crafter schema or label order")
        values = weights["coef"]
        if not (
            isinstance(values, list)
            and len(values) == FEATURES
            and all(
                isinstance(row, list)
                and len(row) == 3
                and all(type(x) in (float, int) and -1e5 < x < 1e5 for x in row)
                for row in values
            )
        ):
            raise ValueError("Invalid Crafter coefficients")
        self.coef = np.asarray(values, dtype=np.float64)
        self.position = (0, 0)
        self.visits = Counter({self.position: 1})
        self.last = self.wood = self.facing = 0

    def _plan(self, grid):
        # Try the nearest reachable tree. If there is none, walk toward the
        # least visited visible frontier and carry that memory across frames.
        q = deque([(CENTER, 0)])
        seen = {CENTER}
        best, fallback = None, 0
        while q:
            (y, x), first = q.popleft()
            for move, (dy, dx) in enumerate(MOVES[1:], 1):
                cell = (y + dy, x + dx)
                if cell in seen or not (0 <= cell[0] < 7 and 0 <= cell[1] < 9):
                    continue
                seen.add(cell)
                if grid[cell] == 2:
                    if first:
                        return first
                    return 5 if self.facing == move else move
                if grid[cell] != 1:
                    continue
                q.append((cell, first or move))
                ry, rx = cell[0] - CENTER[0], cell[1] - CENTER[1]
                pos = (self.position[0] + ry, self.position[1] + rx)
                rank = (
                    self.visits[pos],
                    -(abs(ry) + abs(rx)),
                    (first or move) != self.facing,
                )
                if best is None or rank < best:
                    best, fallback = rank, first or move
        return fallback or 5

    def act(self, obs, info):
        wood = int(info.get("inventory", {}).get("wood", 0))
        action = recipe(wood, self.wood, self.last)
        if action is None:
            grid = (features(obs) @ self.coef).argmax(axis=1).reshape(7, 9)
            action = self._plan(grid)
            if 1 <= action <= 4:
                self.facing = action
                dy, dx = MOVES[action]
                if grid[CENTER[0] + dy, CENTER[1] + dx] == 1:
                    self.position = (self.position[0] + dy, self.position[1] + dx)
                    self.visits[self.position] += 1
        self.last, self.wood = action, wood
        return action
