"""Who is in front, how is everybody, and what is ready: read from Genshin's own screen, never from what was pressed.

    s = Reader().read(picture)      # active slot, health and state of each of the four, skill and burst of the one in front
    t = Team(); t.see(now, s, health)      # keeps it over time: switches, cooldowns, healing, each only when the picture shows it

The places were measured on 1920x1080 pictures of the owner's runs (2026-12-27/28). Everybody who is NOT in front has a small health bar under the
name and a white number; the one in front has a grey number and no small bar; a fallen one has a grey face. A bright skill sign is ready, a grey
one is not; a ready burst is a filled disc in the colour of the element. Nothing here presses a key.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

ROWS = (290, 381, 472, 564)  # the middle of the small bars, at 1920x1080
BAR_X = (1691, 1757)
NUMBER = (1857, 1887)  # x of the white number; it stands 27 to 1 above the bar
FACE = (1775, 1835)
SKILL, BURST = (1699, 992, 30), (1820, 970, 48)  # x, y, radius
READY_FAR = 1615  # x of the sign "burst ready" of somebody not in front
# hue ranges (0..180) of the elements
HUES = {"electro": (125, 150), "anemo": (72, 92), "geo": (18, 30), "hydro": (98, 114)}


@dataclass
class Member:
    health: Optional[float] = None  # 0..1; None: not read (also for the one in front)
    up: Optional[bool] = None  # False: fallen; None: not known
    burst: bool = False  # the sign beside the name


@dataclass
class Screen:
    active: Optional[int] = None
    members: Dict[int, Member] = field(default_factory=dict)
    skill: Optional[bool] = None
    burst: Optional[bool] = None
    can_switch: bool = False  # the list is not faded
    climbing: bool = False  # both keyboard climbing prompts, not just faded bars


def climb_controls(frame) -> bool:
    """Look for the X glyph and adjacent wide Space key at the known HUD scale."""
    h, w = frame.shape[:2]
    if w < 1280 or abs(h / w - 9 / 16) > 0.01:
        return False
    k = w / 1920
    strip = frame[round(1027 * k) : round(1052 * k), round(1595 * k) : round(1747 * k)]
    grey = cv2.resize(cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY), (152, 25))
    for cap in (grey[2:23, 2:28], grey[2:23, 90:150]):
        if (cap > 190).mean() < 0.65 or (cap < 150).mean() < 0.06:
            return False
        if min((cap[:3] > 190).mean(), (cap[-3:] > 190).mean()) < 0.8:
            return False
    y, x = np.indices((13, 12))
    cross = np.abs(np.abs(x - 5.5) - 0.72 * np.abs(y - 6)) < 1.9
    return bool(((grey[5:18, 9:21] < 170) == cross).mean() >= 0.8)


@dataclass
class Role:
    name: str
    element: str
    does: tuple = ()  # "fight", "heal", "shield"
    heals_with: tuple = ()  # keys that heal, best first
    skill_s: float = 10.0  # known cooldowns, used only while the person is not in front and it cannot be seen
    burst_s: float = 20.0


TEAM = {
    1: Role("Keqing", "electro", ("fight",), (), 7.5, 12.0),
    2: Role("Jean", "anemo", ("heal", "fight"), ("q",), 6.0, 20.0),
    3: Role("Noelle", "geo", ("shield", "fight"), (), 24.0, 15.0),
    4: Role("Barbara", "hydro", ("heal",), ("e", "q"), 32.0, 20.0),
}


class Reader:
    def __init__(self, team=None):
        self.team = team or TEAM

    def read(self, full) -> Screen:
        h, w = full.shape[:2]
        k = w / 1920
        if abs(h / w - 9 / 16) > 0.01 or w < 900:  # other shapes were never measured: nothing is known
            return Screen()

        def part(x0, y0, x1, y1):
            return full[round(y0 * k) : max(round(y1 * k), round(y0 * k) + 1), round(x0 * k) : max(round(x1 * k), round(x0 * k) + 1)]  # fmt: skip

        out, white, pale = Screen(), {}, {}
        for slot, y in enumerate(ROWS, 1):
            m = out.members[slot] = Member()
            g = cv2.cvtColor(part(NUMBER[0], y - 27, NUMBER[1], y - 1), cv2.COLOR_BGR2GRAY)  # fmt: skip
            # white paper with a dark digit on it
            white[slot] = float((g >= 235).mean()) >= 0.45 and float((g <= 120).mean()) >= 0.04  # fmt: skip
            m.health = self._bar(part(BAR_X[0], y - 3, BAR_X[1], y + 4))
            face = cv2.cvtColor(part(FACE[0], y - 45, FACE[1], y - 2), cv2.COLOR_BGR2HSV)  # fmt: skip
            name = cv2.cvtColor(part(1690, y - 31, 1758, y - 8), cv2.COLOR_BGR2GRAY)
            clear = float((name >= 215).mean()) >= 0.05  # the list is faded while nobody can be changed (climbing, swimming)
            pale[slot] = not clear
            colour = float((face[..., 1] > 60).mean()) > 0.12
            m.up = True if white[slot] and m.health else None if not white[slot] or not clear else colour  # fmt: skip
            m.burst = self._disc(part(READY_FAR - 24, y - 39, READY_FAR + 24, y + 9), self.team[slot].element, 0.35)  # fmt: skip
        if sum(white.values()) == 3:  # exactly one is not white: that one is in front
            out.active = next(s for s, on in white.items() if not on)
            out.members[out.active] = Member()
            out.can_switch = not all(v for s, v in pale.items() if s != out.active)
            out.climbing = not out.can_switch and climb_controls(full)
            x, y, r = SKILL
            hsv = cv2.cvtColor(part(x - r, y - r, x + r, y + r), cv2.COLOR_BGR2HSV)
            sign = (hsv[..., 1] < 45) & (hsv[..., 2] >= 205)
            out.skill = float(sign.mean()) >= 0.12
            x, y, r = BURST
            out.burst = self._disc(part(x - r, y - r, x + r, y + r), self.team[out.active].element, 0.45)  # fmt: skip
        elif sum(white.values()) < 3:  # a menu, a cut-scene, another screen
            out.members = {s: Member() for s in range(1, 5)}
        return out

    @staticmethod
    def _bar(strip) -> Optional[float]:
        hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
        green = (hsv[..., 0] > 26) & (hsv[..., 0] < 50) & (hsv[..., 1] > 105) & (hsv[..., 2] > 175)  # fmt: skip
        red = ((hsv[..., 0] <= 10) | (hsv[..., 0] >= 170)) & (hsv[..., 1] > 110) & (hsv[..., 2] > 150)  # fmt: skip
        green, red = (m.mean(0) >= 0.25 for m in (green, red))
        for mask, most in ((green, 1.0), (red, 0.36)):
            if mask[:5].any():  # the rounded left end is soft
                begin = int(np.argmax(mask))
                end = int(np.flatnonzero(~np.r_[mask[begin:], False])[0]) + begin
                share = end / len(mask)
                if share <= most:
                    return round(min(1.0, share), 2)
        return None

    @staticmethod
    def _disc(box, element, share) -> bool:
        lo, hi = HUES[element]
        hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
        n = len(hsv)
        yy, xx = np.ogrid[:n, : hsv.shape[1]]
        inside = (yy - n / 2) ** 2 + (xx - n / 2) ** 2 < (n / 2) ** 2
        of = (hsv[..., 0] >= lo) & (hsv[..., 0] <= hi) & (hsv[..., 1] > 90) & (hsv[..., 2] > 130)  # fmt: skip
        sign = (hsv[..., 1] < 70) & (hsv[..., 2] > 215)
        return float(of[inside].mean()) >= share and float(sign[inside].mean()) >= 0.04


@dataclass(frozen=True)
class _Recipient:
    slot: int
    before: Optional[float]


class Team:
    """What is known about the four over time. A change counts only when a later picture shows it."""

    SWITCH_S, USE_S, HEAL_S = 0.8, 1.6, 4.0  # so long a change may take to show
    BURST_S = 4.0  # a burst hides the team list for 2 to 3 seconds
    REST_S = 1.1  # the game allows one change a second
    AGAIN_S = 8.0  # after two failures in a row: something else first
    FALL_S = 0.5  # a grey face must stay so long: one odd picture is no fall
    SICK = 0.25  # a helper with less health than this is not sent out

    def __init__(self, team=None):
        self.roles = team or TEAM
        self.active: Optional[int] = None
        self.health: Dict[int, Optional[float]] = {s: None for s in self.roles}
        self._fresh: Dict[int, float] = {}  # living slots actually read in this frame
        self.up: Dict[int, Optional[bool]] = {s: None for s in self.roles}
        self.can_switch, self.screen = False, Screen()
        self.until: Dict[Tuple[int, str], float] = {}  # not ready before, or not to be tried before
        self.blocked: Dict[int, float] = {}  # slot -> no switch to it before
        self.switching = self.using = self.healing = None
        self._hidden = False  # the team list went away since the last cast
        self.fails: Dict[object, int] = {}
        self.grey: Dict[int, float] = {}  # slot -> since when the face is grey
        self.shield_until = self.changed = -math.inf
        self.log: List[dict] = []
        self.count = {"switched": 0, "switch_failed": 0, "used": 0, "use_failed": 0, "healed": 0, "heal_failed": 0, "fell": 0}  # fmt: skip

    def _note(self, t, what, **more):
        self.log.append({"t": round(t, 1), "team": what, **more, "front": self.active, "health": dict(self.health)})

    def _failed(self, what, key, t, limit=2, **details) -> bool:
        self.count[what] += 1
        self.fails[key] = self.fails.get(key, 0) + 1
        self._note(t, what, who=key, **details)
        return self.fails[key] >= limit

    def see(self, t: float, screen: Screen, front: Optional[float]) -> None:
        """``front``: the big health bar, of the one in front."""
        self.screen, self.can_switch = screen, screen.can_switch
        self._fresh.clear()
        # A missing portrait breaks the evidence for a continuous grey streak.
        for s in list(self.grey):
            member = screen.members.get(s)
            if (
                screen.active is None
                or s == screen.active
                or member is None
                or member.up is not False
            ):
                del self.grey[s]
        if screen.active is None:
            self._check_effects(t)
            return
        self.active = screen.active
        if front is not None and front > 0:
            self._fresh[self.active] = front
        for s, m in screen.members.items():
            if s == self.active:
                self.health[s] = self.health[s] if front is None else front
                self.up[s] = True if front else self.up[s]
            else:
                self.health[s] = m.health if m.health is not None or m.up is not False else 0.0  # fmt: skip
                if m.up is False:  # not sent out from the first look on (health 0), called fallen only when it stays
                    if self.up[s] is not False and t - self.grey.setdefault(s, t) >= self.FALL_S:
                        self.up[s] = False
                        self.count["fell"] += 1
                        self._note(t, "fell", who=s)
                elif m.up:
                    if m.health is not None and m.health > 0:
                        self._fresh[s] = m.health
                    if self.up[s] is False:  # revived, or it never was a fall
                        self._note(t, "up again", who=s)
                    self.up[s] = True
        self._check_effects(t)

    def observed_health(self, slot):
        """Current-frame evidence only, never the HP of an earlier active slot."""
        return self._fresh.get(slot)

    def _check_effects(self, t):
        """A missing team list gives no evidence, but time still passes."""
        if self.switching:
            slot, at = self.switching
            if self.screen.active == slot:
                self.count["switched"] += 1
                self.switching, self.fails[slot], self.changed = None, 0, at
            elif t - at > self.SWITCH_S:
                self.switching = None
                if self._failed("switch_failed", slot, t):
                    self.blocked[slot], self.fails[slot] = t + self.AGAIN_S, 0
        if self.using:
            slot, key, at, was, recipient = self.using
            sign = self.screen.skill if key == "e" else self.screen.burst
            self._hidden |= self.screen.active is None
            most = self.BURST_S if key == "q" and self._hidden else self.USE_S
            # back after the animation with the burst still ready: it never went off
            unused = t - at > self.USE_S and self.screen.active == slot and sign is not False
            if t - at > most or unused or self.screen.active not in (slot, None):
                self.using = None
                if self._failed("use_failed", (slot, key), t):
                    self.until[slot, key], self.fails[slot, key] = t + self.AGAIN_S, 0
            elif self.screen.active == slot and was and sign is False and t > at:
                self._went_off(slot, key, t, recipient)
        if self.healing:
            key, at, recipient = self.healing
            target, before = recipient.slot, recipient.before
            now = self._fresh.get(target)
            if t - at > self.HEAL_S or self.up.get(target) is False:
                self.healing = None
                if self._failed("heal_failed", ("heal", *key), t, target=target):
                    self.until[key], self.fails[("heal", *key)] = t + 30.0, 0
            elif before is not None and now is not None and now >= before + 0.03:
                self.count["healed"] += 1
                self.healing, self.fails[("heal", *key)] = None, 0
                self._note(
                    t, "healed", who=key, target=target, before=before, after=now
                )

    def _went_off(self, slot, key, t, recipient) -> None:
        self.using, self.fails[slot, key] = None, 0
        self.count["used"] += 1
        role = self.roles[slot]
        self.until[slot, key] = t + (role.skill_s if key == "e" else role.burst_s)
        if recipient is not None:
            self.healing = ((slot, key), t, recipient)
        if key == "e" and "shield" in role.does:
            self.shield_until = t + 10.0

    # --- what can be done ---
    def busy(self) -> bool:
        return bool(self.switching or self.using)

    def interrupt_attack(self) -> None:
        """A low-HP switch must not wait for attack confirmation. Keep heal evidence."""
        if self.using and self.heal_target is None:
            self.using = None

    def switch(self, slot, t) -> None:
        self.switching = (slot, t)

    @property
    def heal_target(self) -> Optional[int]:
        pending = self.healing or self.using
        return pending[-1].slot if pending and pending[-1] is not None else None

    def use(self, key, t, target: Optional[int] = None, *, attack=False) -> None:
        """Check every cast. A dual-purpose attack has no intended heal recipient."""
        if self.using or self.active is None:
            return
        recipient = None
        if key in self.roles[self.active].heals_with:
            if self.healing:
                return
            if (
                target is None and not attack
            ):  # legacy calls choose before anyone gains HP
                target = min(self._fresh, key=self._fresh.get, default=self.active)
            if target is not None:
                recipient = _Recipient(target, self._fresh.get(target))
        was = bool(self.screen.skill if key == "e" else self.screen.burst)
        self.using = (self.active, key, t, was, recipient)
        self._hidden = False

    def usable(self, slot, t, least=None) -> bool:
        """May this one be sent out? Only with a health that was read, never fallen or badly hurt."""
        if slot == self.active:
            return True
        h = self.health.get(slot)
        return bool(self.can_switch and self.up.get(slot) and h is not None and h >= (self.SICK if least is None else least)
                    and t - self.changed >= self.REST_S and t >= self.blocked.get(slot, -math.inf))  # fmt: skip

    def ready(self, slot, key, t) -> bool:
        if slot not in self.roles:
            return False
        if self.heal_target is not None and key in self.roles[slot].heals_with:
            # Wait for the first heal's result. Shielding and switching stay available.
            return False
        if t < self.until.get((slot, key), -math.inf):
            # the sign of the one in front is better than a known time, but not than two failures
            return False
        if slot == self.active:
            return bool(self.screen.skill if key == "e" else self.screen.burst)
        return True if key == "e" else self.screen.members.get(slot, Member()).burst

    def heals(self, t) -> list:
        """(slot, key) of every healing that can be used now, the best first: the one in front, then the dedicated healer."""
        out = [(s, k) for s, r in self.roles.items() for k in r.heals_with if self.usable(s, t) and self.ready(s, k, t)]  # fmt: skip
        return sorted(out, key=lambda x: (x[0] != self.active, "fight" in self.roles[x[0]].does))  # fmt: skip

    def shielder(self, t) -> Optional[int]:
        return next((s for s, r in self.roles.items() if "shield" in r.does and self.usable(s, t) and self.ready(s, "e", t)), None)  # fmt: skip

    def fighter(self, t, avoid=(), least=0.10) -> Optional[int]:
        """The first of the fighters that is well enough; the one in front when nobody else can be sent."""
        good = [s for s, r in self.roles.items() if "fight" in r.does and s not in avoid and self.usable(s, t, least)
                and (self.health[s] is None or self.health[s] >= least)]  # fmt: skip
        order = [1, 3, 2, 4]
        return min(good, key=order.index, default=None)
