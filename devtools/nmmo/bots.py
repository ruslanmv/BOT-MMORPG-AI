"""Neural MMO 2.0 bots (docs/neural-mmo-task.md). A bot object controls ONE player and only reads
that player's observation: ``act(obs) -> action dict``."""

from __future__ import annotations

from collections import deque

import numpy as np

WATER, FOLIAGE = 1, 4
IMPASSIBLE = {0, 1, 5, 14, 15}
MOVES = {
    0: (-1, 0),
    1: (1, 0),
    2: (0, 1),
    3: (0, -1),
}  # North, South, East, West; 4 = stay
STAY = 4
# column numbers of nmmo's Tile and Entity observation tables
T_ROW, T_COL, T_MAT = 0, 1, 2
E_ID, E_NPC, E_ROW, E_COL, E_HEALTH, E_FOOD, E_WATER = 0, 1, 2, 3, 12, 13, 14


def move(d: int) -> dict:
    return {"Move": {"Direction": int(d)}}


def me_row(obs, agent_id):
    ent = obs["Entity"]
    rows = ent[ent[:, E_ID] == agent_id]
    return rows[0] if len(rows) else None


def tiles(obs):
    t = obs["Tile"]
    return {
        (int(r), int(c)): int(m) for r, c, m in t if not (r == 0 and c == 0 and m == 0)
    }


def greedy_step(pos, target, passable, rng) -> int:
    best = []
    for d, (dr, dc) in MOVES.items():
        n = (pos[0] + dr, pos[1] + dc)
        if not passable(n):
            continue
        best.append((abs(n[0] - target[0]) + abs(n[1] - target[1]), rng.random(), d))
    return min(best)[2] if best else STAY


class RandomBot:
    def __init__(self, agent_id: int, seed: int = 0):
        self.id, self.rng = agent_id, np.random.default_rng(seed)

    def act(self, obs):
        return move(self.rng.integers(0, 4))


class ForagerBot:
    """Baseline like Neural MMO's scripted forager."""

    LOW = 50

    def __init__(self, agent_id: int, seed: int = 0):
        self.id, self.rng = agent_id, np.random.default_rng(seed)

    def act(self, obs):
        me = me_row(obs, self.id)
        if me is None:
            return move(STAY)
        pos = (int(me[E_ROW]), int(me[E_COL]))
        t = tiles(obs)

        def passable(p):
            return p in t and t[p] not in IMPASSIBLE

        want = None
        if me[E_WATER] < self.LOW and me[E_WATER] <= me[E_FOOD]:
            want = WATER
        elif me[E_FOOD] < self.LOW:
            want = FOLIAGE
        if want is not None:
            spots = [p for p, m in t.items() if m == want]
            if spots:
                goal = min(spots, key=lambda p: abs(p[0] - pos[0]) + abs(p[1] - pos[1]))
                if want == WATER and abs(goal[0] - pos[0]) + abs(goal[1] - pos[1]) == 1:
                    return move(STAY)  # next to water: drink
                if want == FOLIAGE and goal == pos:
                    return move(STAY)
                return move(greedy_step(pos, goal, passable, self.rng))
        return move(self.rng.integers(0, 4))


class SurvivorBot:
    """Ours: remembers every tile it has seen, plans real paths (BFS around obstacles) to the
    resource it needs most, tops up before it runs low, and keeps away from NPCs."""

    def __init__(self, agent_id: int, seed: int = 0):
        self.id, self.rng = agent_id, np.random.default_rng(seed)
        self.map: dict[tuple[int, int], int] = {}
        self.explore = None

    def path_step(self, pos, goals, avoid):
        """First move of a shortest path (BFS over remembered passable tiles) to any goal tile."""
        if pos in goals:
            return STAY
        seen = {pos: None}
        q = deque([pos])
        while q:
            p = q.popleft()
            for d, (dr, dc) in MOVES.items():
                n = (p[0] + dr, p[1] + dc)
                if n in seen:
                    continue
                m = self.map.get(n)
                if (
                    n in goals
                ):  # water goals are tiles NEXT to water, so goals are passable
                    seen[n] = (p, d)
                    while seen[n][0] != pos:
                        n = seen[n][0]
                    return seen[n][1]
                if m is None or m in IMPASSIBLE or n in avoid:
                    continue
                seen[n] = (p, d)
                q.append(n)
                if len(seen) > 4000:
                    return None
        return None

    def act(self, obs):
        me = me_row(obs, self.id)
        if me is None:
            return move(STAY)
        pos = (int(me[E_ROW]), int(me[E_COL]))
        self.map.update(tiles(obs))
        ent = obs["Entity"]
        npcs = [(int(r[E_ROW]), int(r[E_COL])) for r in ent if r[E_ID] < 0]
        avoid = {
            (r + dr, c + dc) for r, c in npcs for dr in (-1, 0, 1) for dc in (-1, 0, 1)
        }

        def next_to_water(p):
            return any(
                self.map.get((p[0] + dr, p[1] + dc)) == WATER
                for dr, dc in MOVES.values()
            )

        food, water = int(me[E_FOOD]), int(me[E_WATER])
        # drink / eat when on the spot and not full
        if (
            water < 90
            and next_to_water(pos)
            and (water <= food or self.map.get(pos) != FOLIAGE)
        ):
            return move(STAY)
        if food < 90 and self.map.get(pos) == FOLIAGE:
            return move(STAY)
        need = WATER if water <= food else FOLIAGE
        for want in (need, FOLIAGE if need == WATER else WATER):
            if want == WATER:
                goals = {
                    p
                    for p, m in self.map.items()
                    if m not in IMPASSIBLE and next_to_water(p) and p not in avoid
                }
            else:
                goals = {
                    p for p, m in self.map.items() if m == FOLIAGE and p not in avoid
                }
            if goals:
                d = self.path_step(pos, goals, avoid)
                if d is not None:
                    return move(d)
        # nothing known: explore toward a new spot, away from NPCs
        if self.explore is None or self.explore == pos or self.rng.random() < 0.05:
            self.explore = (
                pos[0] + int(self.rng.integers(-12, 13)),
                pos[1] + int(self.rng.integers(-12, 13)),
            )

        def passable(p):
            m = self.map.get(p)
            return m is not None and m not in IMPASSIBLE and p not in avoid

        return move(greedy_step(pos, self.explore, passable, self.rng))


BOTS = {"random": RandomBot, "forager": ForagerBot, "survivor": SurvivorBot}
