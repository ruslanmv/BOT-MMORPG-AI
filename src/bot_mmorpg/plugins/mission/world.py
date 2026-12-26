"""MissionWorld: our own small MMORPG test world for repeatable missions (dev and tests; offline, in-process).

One map with everything a farming / fighting / travelling mission needs, deterministic for a seed:
  herbs (green) to gather, monsters (red) that walk to you and WIND UP (turn orange) one step before they hit,
  flags (yellow) to walk to, walls (grey). You are blue.
Actions: up, down, left, right, stay, attack (hits one monster next to you), skill (hits every monster next to you,
needs a rest of SKILL_CD steps), dodge (no damage this step, rest DODGE_CD), gather (take the herb you stand on).
The picture has a status bar under the map: health (red), skill ready (cyan), dodge ready (white), bag (green).
``state()`` is the documented truth for the teacher and the referee; a student only ever gets ``render()``.
Every step reports what happened in ``info["events"]`` (EVENTS), which also trains the event recognizer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

ACTIONS: Tuple[str, ...] = (
    "up",
    "down",
    "left",
    "right",
    "stay",
    "attack",
    "skill",
    "dodge",
    "gather",
)
MOVES = {0: (-1, 0), 1: (1, 0), 2: (0, -1), 3: (0, 1)}
EVENTS: Tuple[str, ...] = (
    "wind_up",
    "hit_taken",
    "dodged",
    "monster_down",
    "herb_taken",
    "flag_reached",
)
SKILL_CD, DODGE_CD, MAX_HP = 5, 3, 10
COLORS = {"floor": (24, 28, 24), "wall": (120, 120, 120), "agent": (50, 110, 240), "monster": (210, 40, 40),
          "wind_up": (255, 150, 0), "herb": (40, 200, 70), "flag": (240, 220, 40)}  # fmt: skip


@dataclass
class WorldConfig:
    size: int = 9
    cell: int = 8
    walls: int = 8
    herbs: int = 3
    monsters: int = 2
    flags: int = 3
    monster_hp: int = 3
    chase: int = 4  # monsters notice you this many cells away
    regrow: int = 6  # steps until a gathered herb grows somewhere else


@dataclass
class Monster:
    pos: Tuple[int, int]
    hp: int
    winding: bool = False


@dataclass
class _State:
    agent: Tuple[int, int] = (0, 0)
    hp: int = MAX_HP
    skill_cd: int = 0
    dodge_cd: int = 0
    bag: int = 0
    defeated: int = 0
    flags_reached: int = 0
    steps: int = 0
    herbs: List[Tuple[int, int]] = field(default_factory=list)
    regrowing: List[int] = field(default_factory=list)
    monsters: List[Monster] = field(default_factory=list)
    flags: List[Tuple[int, int]] = field(default_factory=list)
    walls: frozenset = frozenset()


class MissionWorld:
    actions = ACTIONS

    def __init__(self, config: Optional[WorldConfig] = None):
        self.cfg = config or WorldConfig()
        self.s = _State()
        self.rng = np.random.default_rng(0)

    # ---------------------------------------------------------------- setup
    def _free(self, taken) -> Tuple[int, int]:
        n = self.cfg.size
        for _ in range(500):
            p = (int(self.rng.integers(n)), int(self.rng.integers(n)))
            if p not in taken:
                return p
        raise RuntimeError("map too full")

    def reset(self, seed: int) -> np.ndarray:
        self.rng = np.random.default_rng(seed)
        c, s = self.cfg, _State()
        s.agent = self._free(set())
        taken = {s.agent}
        walls = set()
        for _ in range(c.walls):
            w = self._free(taken)
            taken.add(w)
            walls.add(w)
        s.walls = frozenset(walls)
        for _ in range(c.herbs):
            h = self._free(taken)
            taken.add(h)
            s.herbs.append(h)
        for _ in range(c.monsters):
            m = self._free(taken | self._near(s.agent, 2))
            taken.add(m)
            s.monsters.append(Monster(m, c.monster_hp))
        for _ in range(c.flags):
            f = self._free(taken)
            taken.add(f)
            s.flags.append(f)
        self.s = s
        return self.render()

    @staticmethod
    def _near(p, r):
        return {
            (p[0] + a, p[1] + b) for a in range(-r, r + 1) for b in range(-r, r + 1)
        }

    def _open(self, p) -> bool:
        n = self.cfg.size
        return 0 <= p[0] < n and 0 <= p[1] < n and p not in self.s.walls

    @staticmethod
    def _adjacent(a, b) -> bool:
        return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1

    # ---------------------------------------------------------------- one step
    def step(self, action: int):
        s, c = self.s, self.cfg
        events: Dict[str, int] = {}
        s.steps += 1
        s.skill_cd, s.dodge_cd = max(0, s.skill_cd - 1), max(0, s.dodge_cd - 1)
        name = ACTIONS[action]
        dodging = False
        if action in MOVES:
            d = MOVES[action]
            q = (s.agent[0] + d[0], s.agent[1] + d[1])
            if self._open(q) and all(m.pos != q for m in s.monsters):
                s.agent = q
        elif name == "attack":
            near = [m for m in s.monsters if self._adjacent(m.pos, s.agent)]
            if near:
                min(near, key=lambda m: m.hp).hp -= 1
        elif name == "skill" and s.skill_cd == 0:
            for m in s.monsters:
                if self._adjacent(m.pos, s.agent):
                    m.hp -= 2
            s.skill_cd = SKILL_CD
        elif name == "dodge" and s.dodge_cd == 0:
            dodging, s.dodge_cd = True, DODGE_CD
        elif name == "gather" and s.agent in s.herbs:
            s.herbs.remove(s.agent)
            s.regrowing.append(c.regrow)
            s.bag += 1
            events["herb_taken"] = 1
        down = [m for m in s.monsters if m.hp <= 0]
        if down:
            events["monster_down"] = len(down)
            s.defeated += len(down)
            s.monsters = [m for m in s.monsters if m.hp > 0]
            for _ in down:  # a new monster walks in from far away, so fights repeat
                s.monsters.append(Monster(self._free(self._near(s.agent, 3) | s.walls | set(s.herbs) | set(s.flags) | {m.pos for m in s.monsters}), c.monster_hp))  # fmt: skip
        # monsters: a wound-up monster next to you hits; otherwise wind up when next to you, or walk closer
        for m in s.monsters:
            if m.winding:
                m.winding = False
                if self._adjacent(m.pos, s.agent):
                    if dodging:
                        events["dodged"] = 1
                    else:
                        s.hp -= 2
                        events["hit_taken"] = 1
                continue
            if self._adjacent(m.pos, s.agent):
                m.winding = True
                events["wind_up"] = 1
            elif (
                abs(m.pos[0] - s.agent[0]) + abs(m.pos[1] - s.agent[1]) <= c.chase
                and s.steps % 2 == 0
            ):
                best = m.pos
                for d in MOVES.values():
                    q = (m.pos[0] + d[0], m.pos[1] + d[1])
                    if self._open(q) and q != s.agent and all(o.pos != q for o in s.monsters) and \
                            abs(q[0] - s.agent[0]) + abs(q[1] - s.agent[1]) < abs(best[0] - s.agent[0]) + abs(best[1] - s.agent[1]):  # fmt: skip
                        best = q
                m.pos = best
        # herbs grow back somewhere else
        grown = [t - 1 for t in s.regrowing]
        s.regrowing = [t for t in grown if t > 0]
        for _ in range(len(grown) - len(s.regrowing)):
            s.herbs.append(
                self._free(
                    {s.agent}
                    | s.walls
                    | set(s.herbs)
                    | set(s.flags)
                    | {m.pos for m in s.monsters}
                )
            )
        if s.flags_reached < len(s.flags) and s.agent == s.flags[s.flags_reached]:
            s.flags_reached += 1
            events["flag_reached"] = 1
        if s.steps % 10 == 0:
            s.hp = min(MAX_HP, s.hp + 1)
        done = s.hp <= 0
        return self.render(), 0.0, done, {"events": events, "action": name}

    # ---------------------------------------------------------------- views
    def state(self) -> dict:
        s = self.s
        return {"agent": s.agent, "hp": s.hp, "skill_cd": s.skill_cd, "dodge_cd": s.dodge_cd, "bag": s.bag,
                "defeated": s.defeated, "flags_reached": s.flags_reached, "steps": s.steps, "herbs": list(s.herbs),
                "monsters": [(m.pos, m.hp, m.winding) for m in s.monsters], "flags": list(s.flags),
                "walls": s.walls, "size": self.cfg.size}  # fmt: skip

    def render(self) -> np.ndarray:
        c, s = self.cfg, self.s
        n, k = c.size, c.cell
        img = np.zeros((n * k + k, n * k, 3), np.uint8)
        img[:] = COLORS["floor"]

        def paint(p, rgb, inset=0):
            img[
                p[0] * k + inset : (p[0] + 1) * k - inset,
                p[1] * k + inset : (p[1] + 1) * k - inset,
            ] = rgb

        for w in s.walls:
            paint(w, COLORS["wall"])
        if s.flags_reached < len(s.flags):
            paint(
                s.flags[s.flags_reached], COLORS["flag"], 1
            )  # only the next flag is shown
        for h in s.herbs:
            paint(h, COLORS["herb"], 2)
        for m in s.monsters:
            paint(m.pos, COLORS["wind_up"] if m.winding else COLORS["monster"], 1)
        paint(s.agent, COLORS["agent"], 1)
        bar = img[n * k :]
        bar[:] = (8, 8, 8)
        w = n * k
        bar[1:4, : int(w * 0.5 * max(0, s.hp) / MAX_HP)] = (220, 40, 40)
        if s.skill_cd == 0:
            bar[1:4, int(w * 0.55) : int(w * 0.7)] = (0, 220, 220)
        if s.dodge_cd == 0:
            bar[1:4, int(w * 0.72) : int(w * 0.85)] = (230, 230, 230)
        bar[5:7, : min(w, s.bag * 3)] = (40, 200, 70)
        return img
