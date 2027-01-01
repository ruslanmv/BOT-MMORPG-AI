"""Focus mode: several enemies, one target. The one with the least health left, until it falls; meanwhile dodge, keep the others on one side,
use the skill whenever it is ready. Only decisions: no keys, no pictures. Why these rules: README.md. It never decides WHETHER to fight.

    f = Focus()                                     # one per fight
    f.see(now, boxes)                               # healthbar.find: x0, y0, x1, y1 as shares of the picture; then f.near(boxes) for short bars
    f.turned(degrees)                               # after every camera turn, right is positive
    do, value = f.act(now, hurt, ways_out, skill, burst)
        "turn" degrees | "walk" way | "dash" way | "skill" 0 | "burst" 0 | "hit" 0 | "search" degrees      # ways: from straight ahead
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import List, Optional

VIEW = 80.0  # degrees the picture shows from left to right (as in survival/live.py)


@dataclass
class Foe:
    id: int
    left: float  # degrees from straight ahead of the LEFT end of the bar: it stays while the bar runs empty from the right
    y: float
    wide: float  # the red part now
    full: (
        float  # the longest this bar has been: full health, or as near to it as we saw
    )
    seen: float
    looks: int = 1

    @property
    def life(self) -> float:
        return min(1.0, self.wide / self.full)

    @property
    def bearing(self) -> float:
        return self.left + self.full * VIEW / 2


def apart(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


class Focus:
    LOST_S = 1.5  # a bar in the picture range not seen for so long: that enemy is gone
    BEHIND_S = 6.0  # one outside the picture is remembered longer
    AIM = 12.0  # degrees: straight enough to hit
    DASH_S = 1.2  # between two dashes: strength must last (a dash costs 15 or more of 100 to 240)
    BURST_AT = 2  # enemies, or one that is still nearly full after so many hits
    TOUGH_HITS = 6
    COMBO = 4  # hits in a row; then half a step, because after the last one she cannot do anything for a moment anyway

    def __init__(self, bar_full: float = 0.0):
        """``bar_full``: length of a full bar as a share of the picture, when known; so a half empty bar is not taken for a full one."""
        self.bar_full, self.foes, self.target = bar_full, {}, None
        self._id = itertools.count(1)
        self.dashed = self.skilled = -math.inf
        self.combo = self.hits = self.searches = 0
        self.weak_until, self.now, self.blind = -math.inf, 0.0, 0

    # --- who is there -------------------------------------------------------------------------------------------------------------
    def see(self, now: float, boxes) -> None:
        free, self.now = dict(self.foes), now
        for x0, y0, x1, _ in sorted(boxes, key=lambda b: b[0] - b[2]):
            left, wide = (x0 - 0.5) * VIEW, x1 - x0

            def far(f):
                return abs(f.left - left) + 60 * abs(f.y - y0) + (0 if wide <= f.full * 1.15 else 20)  # fmt: skip

            f = min(free.values(), key=far, default=None)
            if f is not None and far(f) <= 6 + 14 * min(1.0, now - f.seen):
                del free[f.id]
                f.left, f.y, f.wide, f.seen, f.looks = left, y0, wide, now, f.looks + 1
                f.full = max(f.full, wide)
            else:
                n = next(self._id)
                self.foes[n] = Foe(n, left, y0, wide, max(wide, self.bar_full), now)
        for f in list(self.foes.values()):
            keep = self.LOST_S if abs(f.bearing) < VIEW / 2 - 5 else self.BEHIND_S
            if now - f.seen > keep:
                if f.life < 0.7 and f.looks >= 2:
                    self.weak_until = now + 12.0  # it is somewhere with a short bar
                    if f.id == self.target and f.life < 0.45 and abs(f.bearing) < 25:
                        self.blind = 4  # most often the bar is only too short to be seen: finish it
                del self.foes[f.id]
        if self.target not in self.foes:
            self.target, self.hits = None, 0

    def near(self, short_boxes) -> list:
        """Of the bars found with a lower limit for the length: those that continue an enemy already known, and any for 12 seconds after a weakened
        enemy went out of sight. healthbar.find drops bars shorter than about half of a small enemy's: without this an enemy vanishes when
        it is half beaten. At any other time a short red spot is not believed."""
        if self.now <= self.weak_until:
            return list(short_boxes)
        return [b for b in short_boxes if any(abs(f.left - (b[0] - 0.5) * VIEW) < 5 and abs(f.y - b[1]) < 0.06 and f.looks >= 2 for f in self.foes.values())]  # fmt: skip

    def turned(self, degrees: float) -> None:
        for f in self.foes.values():
            f.left = (f.left - degrees + 180) % 360 - 180

    def continue_target(self, now, boxes, short):
        """Only extend the current target. Never seed a new foe from clutter."""
        f = self.foes.get(self.target)
        if f is None or f.looks < 2 or not 0 < now - f.seen <= 1:
            return None

        def distance(b):
            return apart((b[0] - 0.5) * VIEW, f.left) + 60 * abs(b[1] - f.y)

        if any(distance(b) <= 6 for b in boxes):
            return None
        nearby = [
            b
            for b in short
            if 0 < b[2] - b[0] <= f.wide
            and distance(b) <= 3
            and abs(b[1] - f.y) < 0.035
        ]
        return nearby[0] if len(nearby) == 1 else None

    # --- whom ---------------------------------------------------------------------------------------------------------------------
    def choose(self) -> Optional[Foe]:
        """The weakest, with a little for what is nearly straight ahead. The target stays until it is gone: health taken from two enemies stops
        neither. Only one almost beaten, close to the line of sight, may take its place."""

        def cost(f):
            return f.life + 0.4 * min(1.0, abs(f.bearing) / 90)

        best = min(self.foes.values(), key=cost, default=None)
        old = self.foes.get(self.target)
        if old is not None and best is not None and best is not old:
            if not (best.life <= 0.3 and best.life < old.life - 0.25 and abs(best.bearing) < 30):  # fmt: skip
                best = old
        if best is not None and best.id != self.target:
            self.target, self.hits = best.id, 0
        return best

    # --- what ---------------------------------------------------------------------------------------------------------------------
    def back(self, ways_out: List[int]) -> Optional[int]:
        """Away from the enemies in the picture, straight back if it is free: the dash protects whatever its direction, and so they stay in sight."""
        around = [f.bearing for f in self.foes.values()] or [0.0]

        def good(w):
            return min(60.0, min(apart(w, a) for a in around)) - 0.3 * apart(w, 180)

        return max(ways_out, key=good, default=None)

    def act(self, now: float, hurt: bool, ways_out: List[int], skill: bool = False, burst: bool = False, close: bool = True) -> tuple:  # fmt: skip
        """``hurt``: attack_warning says she was hit a moment ago, or an attack is coming. ``close``: near enough to hit."""
        t = self.choose()
        if (
            hurt and not self.foes
        ):  # somebody is there and no bar is long enough to be seen
            self.weak_until = now + 12.0
        if hurt and now - self.dashed >= self.DASH_S:
            way = self.back(ways_out)
            if way is not None:
                self.dashed, self.combo = now, 0
                return "dash", way
        if t is None:
            if skill and now <= self.weak_until:  # it reaches all around
                return "skill", 0
            if self.blind > 0:
                self.blind -= 1
                return "hit", 0
            self.searches += 1
            if (
                self.searches % 6 == 0 and now <= self.weak_until
            ):  # looked all the way round and saw no bar: hit once more where it was
                self.blind = 1
            return "search", 70
        self.searches = self.blind = 0
        # enemies on both sides: one always hits from outside the picture. Walk out, then they come from one side
        around = [f.bearing for f in self.foes.values()]
        if len(around) >= 2 and max(apart(a, b) for a in around for b in around) > 110:
            way = max(ways_out, key=lambda w: min(apart(w, a) for a in around), default=None)  # fmt: skip
            if way is not None and min(apart(way, a) for a in around) >= 40:
                self.combo = 0
                return "walk", way
        if abs(t.bearing) > self.AIM:
            return "turn", round(t.bearing)
        if not close:
            return "walk", 0
        if burst and (len(self.foes) >= self.BURST_AT or (self.hits >= self.TOUGH_HITS and t.life > 0.5)):  # fmt: skip
            return "burst", 0
        if skill:
            return "skill", 0
        if self.combo >= self.COMBO:
            self.combo = 0
            way = self.back(ways_out)
            if way is not None:
                return "walk", way
        self.combo += 1
        self.hits += 1
        return "hit", 0
