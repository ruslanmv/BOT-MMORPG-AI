"""Offline Crafter action student. Only RGB, wood and past actions are inputs."""

from __future__ import annotations

from collections import Counter, deque

import numpy as np

from .action_ranker import ActionRanker
from .crafter_policy import CENTER, MOVES, Policy, features

ACTIONS = ("left", "right", "up", "down", "gather", "place_table", "craft_pickaxe")
CODES = (1, 2, 3, 4, 5, 8, 11)
SPATIAL = (
    "open",
    "tree",
    "facing",
    "facing_tree",
    "reachable_tree",
    "closer_exits",
    "new_ground",
    "reach",
    "turn_back",
    "left",
    "right",
    "up",
    "down",
)
CONTEXT = (
    "bias",
    "wood_0",
    "wood_1",
    "wood_2",
    "wood_3plus",
    "wood_spent",
    "front_tree",
    "front_open",
)
FEATURES = SPATIAL + tuple(f"{a}.{c}" for a in ACTIONS[4:] for c in CONTEXT)


def _near(pos, move):
    dy, dx = MOVES[move]
    return pos[0] + dy, pos[1] + dx


class Encoder:
    """Describe all four exits. Geometry supplies measurements, never an action."""

    def __init__(self, terrain):
        # Reuse the published checkpoint validator, never its planner or recipe.
        self.coef = Policy(terrain).coef
        self.pos = (0, 0)
        self.visits = Counter({self.pos: 1})
        self.facing = self.wood = 0

    def _exits(self, grid):
        # Flood the visible patch once. Credit each cell to its nearest exit.
        # Distances stop at a tree or an obstacle. A tree cannot be crossed.
        distance = np.zeros(4)
        new = np.zeros(4)
        reach = np.zeros(4)
        todo = deque([(_near(CENTER, m), m - 1, 1) for m in range(1, 5)])
        seen = {CENTER}
        while todo:
            cell, i, steps = todo.popleft()
            if cell in seen or not (0 <= cell[0] < 7 and 0 <= cell[1] < 9):
                continue
            seen.add(cell)
            if grid[cell] == 2 and not distance[i]:
                distance[i] = steps
            if grid[cell] != 1:
                continue
            y, x = cell[0] - CENTER[0], cell[1] - CENTER[1]
            extent = abs(y) + abs(x)
            reach[i] = max(reach[i], extent)
            if not self.visits[(self.pos[0] + y, self.pos[1] + x)]:
                new[i] = max(new[i], extent)
            for m in range(1, 5):
                todo.append((_near(cell, m), i, steps + 1))
        return distance, new, reach

    def encode(self, image, context):
        if (
            not isinstance(context, dict)
            or set(context) != {"wood"}
            or type(context["wood"]) is not int
            or not 0 <= context["wood"] <= 9
        ):
            raise ValueError("expected pre-action wood count")
        wood = context["wood"]
        grid = (features(image) @ self.coef).argmax(axis=1).reshape(7, 9)
        self.neighbors = [int(grid[_near(CENTER, i)]) for i in range(1, 5)]
        distance, new, reach = self._exits(grid)
        rows = np.zeros((len(ACTIONS), len(FEATURES)))
        # Compare distances across exits. A faraway visible target should
        # not become less attractive than a dead end. Separate frontier
        # features stop visit history from overwhelming nearby targets.
        exploring = not np.any(distance)
        for i, tile in enumerate(self.neighbors):
            facing = self.facing == i + 1
            rows[i, : len(SPATIAL)] = (
                tile == 1,
                tile == 2,
                facing and exploring,
                facing and tile == 2,
                distance[i] > 0,
                np.count_nonzero((distance > 0) & (distance < distance[i])),
                new[i] / 7 if exploring else 0,
                reach[i] / 7 if exploring else 0,
                exploring and bool(self.visits[_near(self.pos, i + 1)]),
                i == 0,
                i == 1,
                i == 2,
                i == 3,
            )
        front = self.neighbors[self.facing - 1] if self.facing else 0
        state = (
            1,
            wood == 0,
            wood == 1,
            wood == 2,
            wood >= 3,
            max(0, self.wood - wood),
            front == 2,
            front == 1,
        )
        for i in range(3):
            start = len(SPATIAL) + i * len(CONTEXT)
            rows[4 + i, start : start + len(CONTEXT)] = state
        self.wood = wood
        return rows

    def advance(self, index):
        """Training uses the applied action. During play use the prediction."""
        if index < 4:
            self.facing = index + 1
            if self.neighbors[index] == 1:
                self.pos = _near(self.pos, self.facing)
                self.visits[self.pos] += 1


class Student:
    def __init__(self, checkpoint):
        if (
            not isinstance(checkpoint, dict)
            or set(checkpoint) != {"schema", "terrain", "ranker"}
            or checkpoint["schema"] != "crafter-student.v1"
        ):
            raise ValueError("expected Crafter student")
        self.encoder = Encoder(checkpoint["terrain"])
        self.model = ActionRanker(
            checkpoint["ranker"], actions=ACTIONS, features=FEATURES
        )

    def act(self, image, info):
        wood = info.get("inventory", {}).get("wood", 0)
        rows = self.encoder.encode(image, {"wood": int(wood)})
        index = self.model.predict(rows)
        self.encoder.advance(index)
        return CODES[index]
