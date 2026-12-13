"""CourierGrid: an original, isolated research simulator.

Purpose: prove automatic teacher -> student learning end to end on an
environment we are authorized to automate, before any real game. It runs
in-process, offline, with no devices, network or other programs involved.

Documented environment interface
--------------------------------
- ``reset(seed) -> obs``: new episode; layout is a pure function of ``seed``.
- ``step(action) -> (obs, reward, done, info)``: ``action`` in ``ACTIONS``.
- ``state() -> dict``: agent/goal/walls; the *teacher* may read this (it is
  the documented environment API); the *student* only ever sees ``obs``.
- Episodes end on reaching the goal or after ``max_steps``.

Observation: ``(H, W, 3)`` uint8 RGB, same layout the existing trainer
expects for recorded frames. Agent = blue, goal = green, walls = grey.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Sequence

import numpy as np

ACTIONS: tuple[str, ...] = ("up", "down", "left", "right", "stay")
_DELTAS = {0: (-1, 0), 1: (1, 0), 2: (0, -1), 3: (0, 1), 4: (0, 0)}

AGENT_RGB = (40, 90, 230)
GOAL_RGB = (40, 200, 70)
WALL_RGB = (128, 128, 128)
FLOOR_RGB = (20, 20, 20)


@dataclass(frozen=True)
class SimConfig:
    grid: int = 7
    cell_px: int = 9
    max_walls: int = 3
    max_steps: int = 24

    @property
    def obs_px(self) -> int:
        return self.grid * self.cell_px


class CourierGrid:
    """Single-agent navigation task. Deterministic given the seed."""

    action_space: Sequence[str] = ACTIONS

    def __init__(self, config: SimConfig | None = None) -> None:
        self.cfg = config or SimConfig()
        self._rng = np.random.default_rng(0)
        self.agent = (0, 0)
        self.goal = (0, 0)
        self.walls: frozenset = frozenset()
        self.steps = 0
        self.done = True
        self.seed: int | None = None

    # ---- documented API ------------------------------------------------
    def reset(self, seed: int) -> np.ndarray:
        if not isinstance(seed, (int, np.integer)) or seed < 0:
            raise ValueError("seed must be a non-negative int")
        requested = int(seed)
        g = self.cfg.grid
        while True:
            rng = np.random.default_rng(int(seed))
            cells = [(r, c) for r in range(g) for c in range(g)]
            idx = rng.permutation(len(cells))
            agent, goal = cells[idx[0]], cells[idx[1]]
            n_walls = int(rng.integers(0, self.cfg.max_walls + 1))
            walls = frozenset(cells[i] for i in idx[2 : 2 + n_walls])
            if abs(agent[0] - goal[0]) + abs(agent[1] - goal[1]) >= 2 and _bfs_path(
                g, walls, agent, goal
            ):
                break
            seed = int(seed) + 1_000_003  # deterministic re-draw
        self.agent, self.goal, self.walls = agent, goal, walls
        self.steps = 0
        self.done = False
        self.seed = requested
        return self.render()

    def step(self, action: int) -> tuple[np.ndarray, float, bool, dict]:
        if self.done:
            raise RuntimeError("episode finished; call reset()")
        if int(action) not in _DELTAS:
            raise ValueError(f"action must be in 0..{len(ACTIONS) - 1}")
        dr, dc = _DELTAS[int(action)]
        r, c = self.agent[0] + dr, self.agent[1] + dc
        g = self.cfg.grid
        if 0 <= r < g and 0 <= c < g and (r, c) not in self.walls:
            self.agent = (r, c)
        self.steps += 1
        reached = self.agent == self.goal
        self.done = reached or self.steps >= self.cfg.max_steps
        reward = 1.0 if reached else -0.01
        return (
            self.render(),
            reward,
            self.done,
            {"reached_goal": reached, "steps": self.steps},
        )

    def state(self) -> dict:
        return {
            "agent": self.agent,
            "goal": self.goal,
            "walls": sorted(self.walls),
            "grid": self.cfg.grid,
            "steps": self.steps,
            "done": self.done,
        }

    def render(self) -> np.ndarray:
        px = self.cfg.cell_px
        img = np.empty((self.cfg.obs_px, self.cfg.obs_px, 3), dtype=np.uint8)
        img[:] = FLOOR_RGB

        def paint(cell, rgb):
            r, c = cell
            img[r * px + 1 : (r + 1) * px - 1, c * px + 1 : (c + 1) * px - 1] = rgb

        for w in self.walls:
            paint(w, WALL_RGB)
        paint(self.goal, GOAL_RGB)
        paint(self.agent, AGENT_RGB)
        return img


def _bfs_path(grid: int, walls, start, goal) -> list[tuple[int, int]] | None:
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            path = []
            while cur is not None:
                path.append(cur)
                cur = prev[cur]
            return path[::-1]
        for a in range(4):
            dr, dc = _DELTAS[a]
            nxt = (cur[0] + dr, cur[1] + dc)
            if (
                0 <= nxt[0] < grid
                and 0 <= nxt[1] < grid
                and nxt not in walls
                and nxt not in prev
            ):
                prev[nxt] = cur
                q.append(nxt)
    return None


def oracle_action(state: dict) -> int:
    """Shortest-path action from the documented ``state()``. Used by the
    planner teacher; never visible to the student."""
    path = _bfs_path(
        state["grid"],
        frozenset(map(tuple, state["walls"])),
        state["agent"],
        state["goal"],
    )
    if not path or len(path) < 2:
        return 4
    (r0, c0), (r1, c1) = path[0], path[1]
    for a, (dr, dc) in _DELTAS.items():
        if (r0 + dr, c0 + dc) == (r1, c1):
            return a
    return 4


def probe(sim: CourierGrid | None = None) -> dict:
    """Preflight probe: verify reset/step/render behave as documented."""
    sim = sim or CourierGrid()
    obs = sim.reset(12345)
    ok_shape = (
        obs.shape == (sim.cfg.obs_px, sim.cfg.obs_px, 3) and obs.dtype == np.uint8
    )
    obs2, _r, _d, info = sim.step(oracle_action(sim.state()))
    deterministic = np.array_equal(CourierGrid(sim.cfg).reset(12345), obs)
    return {
        "ok": bool(
            ok_shape
            and deterministic
            and "reached_goal" in info
            and obs2.shape == obs.shape
        ),
        "obs_shape": list(obs.shape),
        "actions": list(ACTIONS),
        "deterministic_reset": bool(deterministic),
        "max_steps": sim.cfg.max_steps,
    }
