"""Survival first: judge the danger on every look and say what to do: explore, look, avoid, fight, escape or stop (dev only).

Only decisions, no keys and no pictures: whoever calls it brings what was seen and carries out the answer. A fight starts only
when EVERY check says yes; one no, or one thing not known, is enough to walk around. Leaving a fight needs one reason only.
Design and rule: docs/genshin-survival-mode.md.
"""

from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

EXPLORE, LOOK, AVOID, FIGHT, ESCAPE, STOP = "explore", "look", "avoid", "fight", "escape", "stop"


@dataclass
class Enemy:
    bearing: float  # degrees from straight ahead, right is positive
    distance: float  # metres, roughly
    kind: str = "unknown"  # "small", "strong", "unknown"
    sure: float = 0.5  # that it is an enemy of this kind


@dataclass
class Seen:
    t: float
    health: Optional[float]  # 0..1; None: could not be read
    enemies: List[Enemy] = field(default_factory=list)
    walking: bool = True  # the normal walking screen; False: a menu, climbing, swimming
    place_known: bool = True  # the minimap was matched
    ways_out: List[int] = field(default_factory=list)  # ways (degrees from straight ahead) without water or a wall
    water_near: bool = False
    skill_ready: bool = False
    loading: bool = False


OUT_OF_REACH = "out of reach and harmless: left alone for a while"


@dataclass
class Limits:
    fight_allowed: bool = False  # the owner switches fighting on, for this run
    eyes_passed: bool = False  # the enemy detector passed its check on new places
    start_health: float = 0.8
    leave_health: float = 0.55
    stop_health: float = 0.3
    most_enemies: int = 2
    sure: float = 0.8
    looks: int = 3  # the same answer on so many looks before a fight
    look_s: float = 3.0  # standing still to look; not sure by then: walk around
    fight_s: float = 25.0
    harmless_s: float = 10.0  # so long without losing anything and without an end: out of reach (behind a rock), leave it
    ignore_s: float = 45.0
    escape_s: float = 8.0
    calm_s: float = 5.0  # nothing seen and nothing lost for so long: explore again
    rest_s: float = 60.0  # after running away or a long fight: no new fight
    near: float = 25.0  # metres: only enemies closer than this matter
    fast_loss: float = 0.2  # health lost within 3 seconds
    first_guess: float = 0.25  # health one small enemy costs, until own fights tell
    hit: float = 0.025  # a smaller drop between two steady readings is only an unsteady reading
    run_when_hit: bool = True  # hit while not fighting: get away


class Memory:
    """What fights really cost: health lost per enemy. The guess is the worst of the last ten, never the average.
    A fight she left counts at least 0.5 for the rest of this run; the file keeps what it really cost (live, 2026-12-28: one saved
    0.5 made every later fight impossible, in every run)."""

    def __init__(self, path=None, first_guess=0.25):
        self.path, self.first_guess = Path(path) if path else None, first_guess
        self.left = 0.0
        self.costs = json.loads(self.path.read_text()) if self.path and self.path.exists() else []

    def add(self, lost: float, enemies: int, won: bool) -> None:
        cost = max(0.0, lost) / max(1, enemies)
        self.left = self.left if won else max(self.left, cost, 0.5)
        self.costs = (self.costs + [round(cost, 3)])[-10:]
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.costs))

    def cost(self) -> float:
        # a few lucky fights prove nothing: below five of them the first guess counts too
        return max(self.costs + [self.left] + ([self.first_guess] if len(self.costs) < 5 else []))


class Survival:
    def __init__(self, limits: Limits = None, memory: Memory = None):
        self.lim = limits or Limits()
        self.mem = memory or Memory(first_guess=self.lim.first_guess)
        self.mode, self.why = EXPLORE, "nothing seen"
        self.since = self.rest_until = -math.inf
        self.last_enemy = self.last_loss = -math.inf
        self.no_health_since = None
        self.good_looks = 0
        self.health = deque()  # (t, steady health) of the last 3 seconds
        self.raw = deque(maxlen=3)
        self.at_start = (1.0, 1)
        self.last_fight = ""  # won, left, or no contact
        # did anything get hit in this fight? None: whoever plays cannot tell (then the end decides alone, as before)
        self.touched: Optional[bool] = None
        # was its bar nearly empty when it was last seen? A half full bar that is gone is an enemy out of sight, no victory (2026-12-29)
        self.nearly_empty: Optional[bool] = None

    def dangers(self, s: Seen, near: List[Enemy]) -> List[str]:
        """Every reason against a fight, in plain words."""
        L, out = self.lim, []
        if not L.fight_allowed:
            out.append("fighting is not switched on")
        if not L.eyes_passed:
            out.append("the enemy detector has not passed its check")
        if s.health is None or s.health < L.start_health:
            out.append("not healthy enough")
        if len(near) > L.most_enemies:
            out.append(f"{len(near)} enemies")
        if any(e.kind != "small" for e in near):
            out.append("a strong or unknown enemy")
        if any(e.sure < L.sure for e in near):
            out.append("not sure what it is")
        if s.water_near:
            out.append("water close by")
        if not s.place_known:
            out.append("place not known")
        if len(s.ways_out) < 2:
            out.append("no two ways out")
        if s.t < self.rest_until:
            out.append("resting after the last fight")
        if s.health is not None and s.health - self.mem.cost() * len(near) < L.leave_health:
            out.append("it could cost too much health")
        return out

    def _go(self, s: Seen, mode: str, why: str) -> str:
        if self.mode == FIGHT and mode != FIGHT:
            h0, n = self.at_start
            won = mode in (EXPLORE, AVOID)
            if why == OUT_OF_REACH:  # it proves nothing about what a fight costs
                self.last_fight, self.rest_until = "no contact", s.t + self.lim.ignore_s
            elif won and self.touched is False and self.last_loss < self.since:
                # nobody in sight any more, but nothing was hit: she lost sight of it. Not a win, and it says nothing about the cost.
                self.last_fight = "no contact"
            elif won and self.nearly_empty is False:
                self.last_fight = "gone"  # hit, but nobody saw it fall
            else:
                self.last_fight = "won" if won else "left"
                self.mem.add(h0 - (s.health if s.health is not None else 0.0), n, won)
                if not won:
                    self.rest_until = s.t + self.lim.rest_s
        if mode != self.mode:
            self.since = s.t
        self.mode, self.why = mode, why
        return mode

    def decide(self, s: Seen) -> str:
        L = self.lim
        if self.mode == STOP:  # a person looks first
            return STOP
        if s.loading:
            return self._go(s, STOP, "a loading screen: beaten, or moved to another place")
        if s.health is None:
            self.no_health_since = s.t if self.no_health_since is None else self.no_health_since
            if s.t - self.no_health_since > 1.0:
                return self._go(s, STOP, "health cannot be read")
        else:
            self.no_health_since = None
            # the middle of three readings: one reading alone is a little wrong every time
            self.raw.append(s.health)
            steady = sorted(self.raw)[len(self.raw) // 2]
            if self.health and steady < max(h for t, h in self.health if t >= s.t - 1.0 or t == self.health[-1][0]) - L.hit:
                self.last_loss = s.t
            self.health.append((s.t, steady))
            while self.health[0][0] < s.t - 3.0:
                self.health.popleft()
        lost = max(h for _, h in self.health) - self.health[-1][1] if self.health else 0.0
        near = [e for e in s.enemies if e.distance <= L.near]
        # A brief interruption may keep LOOK active, but the next sighting
        # must start a new sequence of clear observations.
        if not near or not s.walking or s.health is None:
            self.good_looks = 0
        if near:
            self.last_enemy = s.t
        hurt = s.t - self.last_loss < 3.0
        if s.health is not None and s.health < L.stop_health and not near and not hurt:
            return self._go(s, STOP, "health is very low and nobody is near: heal first")
        # one reason is enough to get away
        if self.mode == ESCAPE:
            if not near and not hurt and s.t - max(self.last_enemy, self.last_loss) > L.calm_s:
                if s.health is not None and s.health < L.leave_health:
                    return self._go(s, STOP, "safe again, but health is low: heal first")
                return self._go(s, EXPLORE, "safe again")
            if s.t - self.since > L.escape_s * 3 and hurt:
                return self._go(s, STOP, "cannot get away")
            return self._go(s, ESCAPE, self.why)
        away = ""
        if s.health is not None and s.health < L.leave_health and (near or hurt):
            away = "health is low"
        elif lost >= L.fast_loss:
            away = "health drops fast"
        elif self.mode == FIGHT:
            if len(near) > L.most_enemies:
                away = "more enemies came"
            elif any(e.kind == "strong" for e in near):
                away = "a strong enemy came"
            elif s.t - self.since > L.fight_s:
                away = "the fight takes too long"
            elif s.water_near:
                away = "water close by"
        elif hurt and L.run_when_hit:
            away = "hit by something"
        if away:
            return self._go(s, ESCAPE, away)
        if not s.walking and self.mode != FIGHT:
            return self._go(s, self.mode, "not walking: the explorer decides")
        if self.mode == FIGHT:
            unhurt = self.last_loss < self.since and s.health is not None and s.health >= self.at_start[0] - L.hit
            if near and unhurt and s.t - self.since > L.harmless_s:
                return self._go(s, AVOID, OUT_OF_REACH)
            if near or s.t - self.last_enemy < 2.0:
                return self._go(s, FIGHT, "every check says yes")
            return self._go(s, EXPLORE, "nobody left")
        if near:
            no = self.dangers(s, near)
            self.good_looks = 0 if no else self.good_looks + 1
            if self.good_looks >= L.looks:
                self.at_start = (s.health, len(near))
                self.good_looks = 0
                return self._go(s, FIGHT, "every check says yes")
            if no or self.mode == AVOID or (self.mode == LOOK and s.t - self.since > L.look_s):
                return self._go(s, AVOID, "; ".join(no) or "could not be sure in time")
            return self._go(s, LOOK, "stand still and look again")
        if self.mode == LOOK and s.t - self.last_enemy < 0.7:  # missed on one look
            return self._go(s, LOOK, self.why)
        self.good_looks = 0
        if self.mode == AVOID and s.t - self.last_enemy < 2.0:
            return self._go(s, AVOID, self.why)
        return self._go(s, EXPLORE, "nothing near")


def way_out(s: Seen) -> Optional[int]:
    """The free way with the most room to the nearest enemies, or None."""
    foes = sorted(s.enemies, key=lambda e: e.distance)[:4]

    def room(w):
        return min((abs((w - e.bearing + 180) % 360 - 180) for e in foes), default=180.0)

    return max(s.ways_out, key=room, default=None)


class Fighter:
    """The simplest fight that is not silly: face the nearest enemy, close in, hit; step aside after a hit; skill when ready."""

    def __init__(self, reach=2.5, dodge_rest=1.5):
        self.reach, self.dodge_rest = reach, dodge_rest
        self.last_health, self.dodged = None, -math.inf

    def act(self, s: Seen) -> tuple:
        """("turn", degrees), ("walk", 0), ("dodge", way), ("skill", 0), ("hit", 0) or ("wait", 0)"""
        hit = self.last_health is not None and s.health is not None and s.health < self.last_health - 0.025
        self.last_health = s.health if s.health is not None else self.last_health
        if hit and s.t - self.dodged >= self.dodge_rest:
            self.dodged = s.t
            return "dodge", way_out(s) or 180
        if not s.enemies:
            return "wait", 0
        e = min(s.enemies, key=lambda e: e.distance)
        if abs(e.bearing) > 20:
            return "turn", round(e.bearing)
        if e.distance > self.reach:
            return "walk", 0
        return ("skill", 0) if s.skill_ready else ("hit", 0)
