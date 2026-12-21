"""Lux AI Season 3 bots (docs/luxai-s3-task.md). Each bot is a class with
``act(obs, step) -> int16 array (16, 3)`` and sees only its own team's observation."""

from __future__ import annotations

import numpy as np

W = H = 24
ASTEROID = 2
DIRS = {1: (0, -1), 2: (1, 0), 3: (0, 1), 4: (-1, 0)}  # up, right, down, left


def mirror(x: int, y: int) -> tuple[int, int]:
    """The map is symmetric across the anti-diagonal."""
    return W - 1 - y, H - 1 - x


def step_toward(pos, target, blocked=None, rng=None) -> int:
    """A move that gets closer to target, avoiding blocked tiles (asteroids) if possible."""
    x, y = int(pos[0]), int(pos[1])
    tx, ty = target
    if (x, y) == (tx, ty):
        return 0
    options = []
    for a, (dx, dy) in DIRS.items():
        nx, ny = x + dx, y + dy
        if not (0 <= nx < W and 0 <= ny < H):
            continue
        if blocked is not None and blocked[nx, ny]:
            continue
        d = abs(tx - nx) + abs(ty - ny)
        options.append((d, rng.random() if rng is not None else 0, a))
    if not options:
        return 0
    return min(options)[2]


class RandomBot:
    def __init__(self, team: int, seed: int = 0):
        self.team, self.rng = team, np.random.default_rng(seed)

    def act(self, obs, step):
        a = np.zeros((16, 3), dtype=np.int16)
        a[:, 0] = self.rng.integers(0, 5, 16)
        return a


class SeekerBot:
    """Baseline like the official starter kit: go to the nearest seen relic, else explore."""

    def __init__(self, team: int, seed: int = 0):
        self.team, self.rng = team, np.random.default_rng(seed)
        self.relics: set[tuple[int, int]] = set()
        self.explore: dict[int, tuple[int, int]] = {}

    def act(self, obs, step):
        a = np.zeros((16, 3), dtype=np.int16)
        for i, m in enumerate(obs["relic_nodes_mask"]):
            if m:
                self.relics.add(tuple(int(v) for v in obs["relic_nodes"][i]))
        pos = obs["units"]["position"][self.team]
        for u in np.where(obs["units_mask"][self.team])[0]:
            p = pos[u]
            if self.relics:
                t = min(self.relics, key=lambda r: abs(r[0] - p[0]) + abs(r[1] - p[1]))
                if abs(t[0] - p[0]) + abs(t[1] - p[1]) <= 4:  # near: wander around it
                    a[u, 0] = self.rng.integers(0, 5)
                    continue
            else:
                t = self.explore.get(u)
                if (
                    t is None
                    or (abs(t[0] - p[0]) + abs(t[1] - p[1])) <= 1
                    or step % 20 == 0
                ):
                    t = (int(self.rng.integers(0, W)), int(self.rng.integers(0, H)))
                    self.explore[u] = t
            a[u, 0] = step_toward(p, t, rng=self.rng)
        return a


class PlannerBot:
    """Ours: remembers relics (and their mirror images), works out which tiles score from the
    team's point changes, parks one unit per scoring tile and explores with the rest."""

    def __init__(self, team: int, seed: int = 0):
        self.team, self.rng = team, np.random.default_rng(seed)
        self.relics: set[tuple[int, int]] = set()
        self.blocked = np.zeros((W, H), dtype=bool)
        self.seen = np.zeros((W, H), dtype=bool)
        self.good: set[tuple[int, int]] = set()  # tiles known to score
        self.bad: set[tuple[int, int]] = set()  # tiles known not to score
        self.last_points = 0
        self.last_on: list[tuple[int, int]] = []
        self.explore: dict[int, tuple[int, int]] = {}

    def candidates(self) -> set[tuple[int, int]]:
        c = set()
        for rx, ry in self.relics:
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    x, y = rx + dx, ry + dy
                    if 0 <= x < W and 0 <= y < H and (x, y) not in self.bad:
                        c.add((x, y))
        return c

    def learn(self, obs):
        # The engine scores the tiles units stand on AFTER this step's moves, so the point change
        # seen now belongs to the units' current tiles (each tile counts once, and units with
        # negative energy do not count).
        pos = obs["units"]["position"][self.team]
        en = obs["units"]["energy"][self.team]
        self.last_on = sorted(
            {
                (int(pos[u][0]), int(pos[u][1]))
                for u in np.where(obs["units_mask"][self.team])[0]
                if en[u] >= 0
            }
        )
        pts = int(obs["team_points"][self.team])
        gained = pts - self.last_points
        if obs["match_steps"] == 0 or gained < 0:  # new match: points reset
            gained = None
        cand = self.candidates()
        on = [t for t in self.last_on if t in cand or t in self.good]
        unknown = [t for t in on if t not in self.good]
        if gained is not None and on:
            known = sum(1 for t in on if t in self.good)
            extra = gained - known
            if extra <= 0:
                self.bad.update(unknown)
            elif extra == len(unknown):
                for t in unknown:
                    self._mark_good(t)
        self.last_points = pts

    def _mark_good(self, t):
        self.good.add(t)
        self.good.add(mirror(*t))

    def act(self, obs, step):
        me = self.team
        for i, m in enumerate(obs["relic_nodes_mask"]):
            if m:
                r = tuple(int(v) for v in obs["relic_nodes"][i])
                self.relics.add(r)
                self.relics.add(mirror(*r))
        sm = obs["sensor_mask"]
        self.seen |= sm
        tt = obs["map_features"]["tile_type"]
        self.blocked[sm] = tt[sm] == ASTEROID
        self.learn(obs)

        a = np.zeros((16, 3), dtype=np.int16)
        pos = obs["units"]["position"][me]
        units = [int(u) for u in np.where(obs["units_mask"][me])[0]]
        targets = sorted(self.good) + sorted(self.candidates() - self.good)
        free = set(units)
        # greedy: closest free unit to each target, known-good tiles first
        for t in targets:
            if not free or self.blocked[t]:
                continue
            u = min(free, key=lambda k: abs(pos[k][0] - t[0]) + abs(pos[k][1] - t[1]))
            free.discard(u)
            a[u, 0] = step_toward(pos[u], t, self.blocked, self.rng)
        # the rest explore tiles nobody has seen yet (and their mirror is unknown too)
        unseen = np.argwhere(~self.seen)
        for u in free:
            p = pos[u]
            t = self.explore.get(u)
            if t is None or self.seen[t] or step % 25 == 0:
                if len(unseen):
                    k = unseen[self.rng.integers(len(unseen))]
                    t = (int(k[0]), int(k[1]))
                else:
                    t = (int(self.rng.integers(0, W)), int(self.rng.integers(0, H)))
                self.explore[u] = t
            a[u, 0] = step_toward(p, t, self.blocked, self.rng)
        return a


BOTS = {"random": RandomBot, "seeker": SeekerBot, "planner": PlannerBot}
