"""Is she being attacked right now, and from where? Judged on every look from several signs, because each one alone is often wrong.
No keys and no pictures: whoever calls it brings the signs, and carries out the answer. The rule in full: README.md.

    j = Judge()
    a = j.look(Signs(t=now, health=0.93, bars=[-20.0], marker=-35.0))      # degrees from straight ahead, right is positive
    if a.keep_moving: ...     # just hurt: never stand still from here on. Early and cheap, so it may be wrong (a fall)
    if a.attacked: ...        # surely an enemy: fight or run. a.unseen: hurt again and again by something out of sight
        way = sidestep(a.side, ways_out)                                    # degrees from straight ahead, or None: no free way
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Signs:
    """One look. A sign nobody can read yet stays at its default and simply never helps."""

    t: float
    health: Optional[float] = None  # 0..1; None: could not be read
    bars: List[float] = field(default_factory=list)  # where enemy health bars are seen
    marker: Optional[float] = (
        None  # the game's own red "enemy here" mark on the ground: where it points
    )
    status: bool = False  # Wet, Burning and so on over the character
    numbers: bool = False  # red damage numbers at the character
    walking: bool = True  # the normal walking screen


@dataclass
class Alarm:
    attacked: bool
    since: Optional[float]
    side: Optional[
        float
    ]  # degrees from straight ahead; None: not in sight, so probably behind
    why: str
    unseen: bool = False  # hurt again and again with no enemy sign: burning ground, or an enemy out of sight
    keep_moving: bool = False  # hurt a moment ago, or attacked


class Judge:
    HIT = 0.025  # a smaller drop is only an unsteady reading (as in survival.py)
    CHANGED = 0.2  # health jumps up by itself: another character, or healed; old losses say nothing any more
    HARM_S, SIGHT_S, AGAIN_S, CALM_S = 2.5, 1.2, 6.0, 3.0

    def __init__(self):
        self.level = None  # the last health that two looks agreed on
        self.maybe = None  # a lower reading that waits for the next look
        self.losses = deque(maxlen=4)
        self.looks, self.seen = {}, {}  # sign -> last looks, last time it was sure
        self.where = {}  # sign -> (time, degrees)
        self.since = self.last = None
        self.unseen = False

    def _health(self, s: Signs) -> None:
        h = s.health
        if h is None:
            return
        if self.level is None or h > self.level + self.CHANGED:
            self.level, self.maybe = h, None
            self.losses.clear()
        elif h < self.level - self.HIT:
            if self.maybe is None:  # one reading alone is not believed
                self.maybe = h
            else:
                self.losses.append((s.t, self.level - max(h, self.maybe)))
                self.level, self.maybe = max(h, self.maybe), None
        else:
            # healing and the small unsteadiness of the reading: follow up quickly, down slowly
            self.level, self.maybe = max(h, self.level - 0.002), None

    def look(self, s: Signs) -> Alarm:
        self._health(s)
        for name, there in (("bar", bool(s.bars)), ("marker", s.marker is not None), ("status", s.status), ("numbers", s.numbers)):  # fmt: skip
            # one look alone can be wrong: a sign counts when it was there on two of the last four looks
            self.looks.setdefault(name, deque(maxlen=4)).append(there)
            if sum(self.looks[name]) >= 2:
                self.seen[name] = s.t
        if s.bars:
            self.where["bar"] = (s.t, min(s.bars, key=abs))
        if s.marker is not None:
            self.where["marker"] = (s.t, s.marker)

        def fresh(name, seconds):
            return s.t - self.seen.get(name, -1e9) <= seconds

        lost = bool(self.losses) and s.t - self.losses[-1][0] <= self.HARM_S
        harm = lost or fresh("numbers", self.SIGHT_S)
        enemy = [n for n in ("marker", "bar") if fresh(n, self.SIGHT_S)]
        # A fall takes health and shows red numbers; rain makes her wet beside a harmless enemy. So: harm together with an enemy
        # sign, or the game's own mark together with a bar; never two signs of the same kind.
        why = ""
        again = len(self.losses) >= 2 and self.losses[-1][0] - self.losses[-2][0] >= 0.5 and s.t - self.losses[-2][0] <= self.AGAIN_S  # fmt: skip
        if harm and enemy:
            why, self.unseen = f"hurt, and an enemy sign: {' and '.join(enemy)}", False
        elif len(enemy) == 2 and self._agree(s.t):
            why, self.unseen = "the enemy mark points at a bar close by", False
        elif lost and again:
            why = "hurt again and again by something out of sight"
            self.unseen = self.unseen or self.since is None
        if why:
            self.since = s.t if self.since is None else self.since
            self.last, self.why = s.t, why
        elif self.since is not None and s.t - self.last > self.CALM_S:
            self.since, self.unseen = None, False
        side = None
        for name in ("marker", "bar"):
            if side is None and name in self.where and s.t - self.where[name][0] <= self.SIGHT_S:  # fmt: skip
                side = self.where[name][1]
        on = self.since is not None
        return Alarm(
            on, self.since, side, self.why if on else "", on and self.unseen, on or harm
        )

    def _agree(self, now) -> bool:
        a, b = self.where.get("marker"), self.where.get("bar")
        return bool(a and b) and max(now - a[0], now - b[0]) <= self.SIGHT_S and apart(a[1], b[1]) <= 40  # fmt: skip

    def turned(self, degrees: float) -> None:
        """The camera turned to the right by so much: what was seen is now that much more to the left."""
        self.where = {k: (t, (d - degrees + 180) % 360 - 180) for k, (t, d) in self.where.items()}  # fmt: skip


def apart(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def sidestep(side: Optional[float], ways_out: List[float], now: Optional[float] = None) -> Optional[float]:  # fmt: skip
    """The free way to keep moving on while deciding: past the enemy, a little away from it, never at it. ``side`` None: it is behind,
    so ahead is good. ``now``: the way she goes already; kept while it is good, because swinging to and fro is standing still."""
    side = 180.0 if side is None else side
    good = [w for w in ways_out if apart(w, side) >= 60]
    if now is not None and any(apart(w, now) < 1 for w in good):
        return now
    return min(good or ways_out, key=lambda w: (abs(apart(w, side) - 105), abs(w)), default=None)  # fmt: skip
