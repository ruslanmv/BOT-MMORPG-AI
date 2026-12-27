"""The short fixed fighting rule (docs/xonotic-team-fighter-task.md). It gets what is seen in the picture and answers with
keys and turning speed. In training the game's labels say what is seen; in a test the learned eyes do, nothing else."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

DEG_X, DEG_Y = (
    53.1 * 2,
    36.9 * 2,
)  # what the picture shows, side to side and top to bottom


def angles(x: float, y: float) -> tuple:
    """Degrees to turn right and down until this place (0..1) is in the middle: the opposite of fight_env.project."""
    across, down = (2 * x - 1) * 4 / 3, (2 * y - 1) * 0.75
    return math.degrees(math.atan(across)), math.degrees(math.atan2(down, math.hypot(1, across)))  # fmt: skip


OLD = 0.08  # seconds between the moment in the picture and our answer
STILL = 0.02  # less change than this while walking straight: something is in the way
FAST = 220.0  # degrees a second, a quick human turn


@dataclass
class Seen:
    ally: bool
    x: float  # middle of the fighter in the picture, 0..1
    y: float
    size: float  # height, 0..1


@dataclass
class Act:
    forward: bool = False
    back: bool = False
    left: bool = False
    right: bool = False
    jump: bool = False
    fire: bool = False
    yaw: float = 0.0
    pitch: float = 0.0


def from_labels(others: list) -> list:
    return [Seen(o.ally, (o.box[0] + o.box[2]) / 2, (o.box[1] + o.box[3]) / 2, o.box[3] - o.box[1])
            for o in others if o.box and o.seen and not o.dead and o.box[3] - o.box[1] > 0.015]  # fmt: skip


def ally_in_the_way(seen: list) -> bool:
    """An ally in the middle of the picture, with room for the shot to spread: never shoot then."""
    return any(s.ally and abs(s.x - 0.5) < 0.03 + 0.35 * s.size and abs(s.y - 0.5) < 0.06 + 0.6 * s.size for s in seen)  # fmt: skip


class Fighter:
    def __init__(self, seed: int = 0):
        self.r = random.Random(seed)
        self.side, self.change, self.still, self.away = 1, 0.0, 0, 0.0
        self.seen = (
            None  # (time, degrees off, our turning) of the last picture with an enemy
        )
        self.speed = self.last = self.before = (
            0.0  # the enemy's, and our last two turning speeds
        )
        self.look, self.turn, self.blocked, self.straight = 0.0, 0.0, False, False

    def act(self, seen: list, t: float, change: float = 1.0) -> Act:
        """`t`: seconds; `change`: see changed()."""
        a = self.choose(seen, t, change)
        self.before, self.last = self.last, a.yaw
        return a

    def choose(self, seen: list, t: float, change: float) -> Act:
        """`t`: seconds; `change`: how much the picture changed since the last one (0 = nothing: we walk into a wall)."""
        enemies = [s for s in seen if not s.ally]
        if t > self.change:
            self.side, self.change = -self.side, t + self.r.uniform(0.6, 1.6)
        if enemies:
            self.still = 0
            # the biggest one, and among equals the one nearest to the middle: less turning
            e = max(enemies, key=lambda s: s.size - 0.3 * abs(s.x - 0.5))
            dx, dy = angles(e.x, e.y)
            # The enemy's own movement across the view: how it moved in the picture plus how we turned meanwhile. The
            # picture is about OLD seconds old: count the enemy's movement and our turning since then as well.
            if (
                self.seen
                and 0.02 < t - self.seen[0] < 0.4
                and abs(dx - self.seen[1]) < 25
            ):
                v = (dx - self.seen[1]) / (t - self.seen[0]) + self.seen[2]
                self.speed += 0.3 * (max(-150.0, min(150.0, v)) - self.speed)
            else:
                self.speed = 0.0
            now = dx + (self.speed - self.last) * OLD
            yaw = max(-FAST, min(FAST, 4 * now + self.speed))
            self.seen = (t, dx, (self.last + self.before) / 2)
            on = abs(e.x - 0.5) < 0.008 + 0.13 * e.size and abs(e.y - 0.5) < 0.02 + 0.45 * e.size  # fmt: skip
            return Act(forward=e.size < 0.35, back=e.size > 0.7, left=self.side < 0, right=self.side > 0,
                       fire=on and not ally_in_the_way(seen), yaw=yaw, pitch=max(-FAST, min(FAST, 5 * dy)))  # fmt: skip
        self.seen = None
        # Nobody in sight: walk straight, so that a picture that stands still means a wall; look around now and then.
        # `change` only counts after a straight step: turning moves the picture even at a wall.
        if t < self.away:
            return Act(
                back=self.blocked,
                jump=self.blocked,
                forward=not self.blocked,
                yaw=self.turn,
            )
        self.still = self.still + 1 if self.straight and change < STILL else 0
        self.straight = False
        if self.still >= 3:
            self.away, self.still, self.blocked = t + self.r.uniform(0.5, 1.0), 0, True
            self.turn, self.look = 170.0 * self.side, t + 2.5
        elif t > self.look:
            self.away, self.blocked = t + self.r.uniform(0.3, 0.8), False
            self.turn, self.look = (
                self.r.choice((-90.0, 90.0)),
                t + self.r.uniform(1.5, 3.0),
            )
        else:
            self.straight = True
            return Act(forward=True)
        return Act(
            back=self.blocked,
            jump=self.blocked,
            forward=not self.blocked,
            yaw=self.turn,
        )


class Sharp(Fighter):
    """The rule for the new eyes. Measured 2026-12-27: with perfect eyes the first rule had its crosshair on a visible enemy
    in 1 of 9 pictures only. Different here: it counts every turn it asked for since the picture was taken; it knows how its
    own steps to the side move the enemy across the view; it goes on turning when the eyes miss him for a moment (and
    never shoots then); and it looks straight ahead again when nobody is there."""

    AGE = 0.05  # how old a picture is when it arrives, see learn.py
    WORK = 0.05  # from its arrival until our answer works in the game (measured in 5400 steps, 2026-12-27)
    PULL = 8.0  # how fast an error is turned away, per second
    STEP_ASIDE = 317.0  # degrees a second at size 1: 255 units a second to the side, a fighter is 69 units high
    COAST = 0.45  # seconds it goes on after the last sight
    # Seconds of plain walking between two looks all around. Off: in six matches each, an enemy was in view in 14% of the
    # pictures with it (every 3 s) and in 15.5% without.
    SCAN = math.inf
    HUNT = 2.5  # then so long it walks to where he was last seen
    # Nobody to fight and nobody to hunt: walk after a far ally, who is often on the way to a fight (off; see the log of 2026-12-27).
    FOLLOW = False
    NEAR = 0.3  # an ally this big in the picture is close enough: walk on as usual

    def __init__(self, seed: int = 0):
        super().__init__(seed)
        self.tilt = 0.0  # how far down we look, from our own turning only
        self.asked = []  # (from when, yaw, pitch, moving aside)
        self.hunt = None  # (until when, which way)
        self.around = (
            None  # (where the view was when we began to look around, which way round)
        )
        self.next_look = self.SCAN
        self.track = None  # (time of the picture, degrees right in the world, his own speed, size)
        self.facing = (
            0.0  # degrees we turned right since the start, up to the first of `asked`
        )

    def turned(self, when: float) -> tuple:
        """How far we had turned (right, down) at this moment, from the speeds we asked for."""
        yaw = pitch = 0.0
        for i, (start, y, p, _) in enumerate(self.asked):
            end = min(when, self.asked[i + 1][0] if i + 1 < len(self.asked) else when)
            if end > start:
                yaw, pitch = yaw + y * (end - start), pitch + p * (end - start)
        return self.facing + yaw, max(-89.0, min(89.0, self.tilt + pitch))

    def act(self, seen: list, t: float, change: float = 1.0) -> Act:
        a = self.choose(seen, t, change)
        begins = t + self.WORK
        while len(self.asked) > 1 and self.asked[1][0] < t - 0.3:
            until = self.asked[1][0]
            self.facing, self.tilt = self.turned(until)
            self.asked.pop(0)
        self.asked.append((begins, a.yaw, a.pitch, (a.right - a.left)))
        return a

    def stopped(self, t: float) -> None:
        """All keys are let go at the picture of time `t`; an answer to it, if there was one, was never sent."""
        self.asked = [a for a in self.asked if a[0] < t + self.WORK]
        self.asked.append((t + self.WORK, 0.0, 0.0, 0))
        self.track = None

    def look_around(self, facing: float, t: float) -> Act:
        """One whole turn of the view while we go on in the same direction, with the keys that this needs."""
        if self.around is None:
            self.around = (facing, self.side)
        start, side = self.around
        rel = (
            start - facing + 180
        ) % 360 - 180  # where we walk to, seen from where we look
        if abs(facing - start) > 345:
            self.around, self.next_look, self.look = None, t + self.SCAN, t + self.SCAN / 2  # fmt: skip
        self.straight, self.still, self.away = False, 0, 0.0
        return Act(forward=abs(rel) < 67.5, back=abs(rel) > 112.5, right=22.5 < rel < 157.5, left=-157.5 < rel < -22.5,
                   yaw=FAST * side)  # fmt: skip

    def same(self, before) -> bool:
        """Is the enemy of this picture the one we followed just before (`before`: the track of then)?"""
        now = self.track
        if not before or not now or not 0.02 < now[0] - before[0] < 0.25:
            return False
        wide = 45 * now[3]  # degrees: about one and a half fighters
        return abs(now[1] - before[1]) < 5 + wide + 60 * (now[0] - before[0])

    def shot(self, t: float) -> tuple:
        """After act() for the picture of time `t`: will the crosshair be on the enemy when a shot leaves now? And where
        in that picture the crosshair will then be (0..1), because it turns on meanwhile."""
        if not self.track:
            return False, (0.5, 0.5)
        was, place, speed, size, high = self.track
        (a0, d0), (a1, d1) = self.turned(t - self.AGE), self.turned(t + self.WORK)
        aside = (
            self.asked[-2][3] if len(self.asked) > 1 else 0
        )  # the keys that are held until then
        off = (
            place
            + (speed - self.STEP_ASIDE * aside * size) * (t + self.WORK - was)
            - a1
        )
        half = (
            math.degrees(math.atan(16 / 69 * 1.5 * size)),
            math.degrees(math.atan(0.45 * 1.5 * size)),
        )
        right, down = (
            math.radians(max(-60.0, min(60.0, v))) for v in (a1 - a0, d1 - d0)
        )
        x = 0.5 + math.tan(right) * 3 / 8
        y = 0.5 + math.tan(down) * math.hypot(1, math.tan(right)) / 1.5
        return abs(off) < half[0] and abs(high - d1) < half[1], (x, y)

    def new_life(self) -> None:
        self.tilt, self.asked, self.track, self.facing = 0.0, [], None, 0.0
        self.hunt = self.around = None

    def choose(self, seen: list, t: float, change: float) -> Act:
        enemies = [s for s in seen if not s.ally]
        if t > self.change:
            self.side, self.change = -self.side, t + self.r.uniform(0.8, 1.8)
        shot, then = t - self.AGE, t + self.WORK
        at, down = self.turned(shot)
        aside = self.asked[-1][3] if self.asked else 0
        e = None
        if enemies:
            self.still = 0
            e = max(enemies, key=lambda s: s.size - 0.3 * abs(s.x - 0.5))
            dx, dy = angles(e.x, e.y)
            place, speed = at + dx, 0.0
            if self.track and 0.02 < shot - self.track[0] < self.COAST:
                was, before, speed, size = self.track[:4]
                ours = -self.STEP_ASIDE * aside * (size + e.size) / 2
                v = (place - before) / (shot - was) - ours
                speed = speed + 0.35 * (v - speed) if abs(v) < 250 else 0.0
            self.track = (shot, place, speed, e.size, down + dy)
        elif self.track and shot - self.track[0] > self.COAST:
            self.hunt = (t + self.HUNT, self.track[1])
            self.track = None
        if self.track:
            self.hunt = self.around = None
            self.next_look = (
                t + self.HUNT + 0.5
            )  # when he is gone and not found again: look around first
            was, place, speed, size, high = self.track
            now, look = self.turned(then)
            # he moves on, and our next step to the side (already begun or about to) moves the view past him
            drift = speed - self.STEP_ASIDE * aside * size
            off = place + drift * (then - was) - now
            nxt = speed - self.STEP_ASIDE * self.side * size
            yaw = max(-FAST, min(FAST, self.PULL * off + nxt))
            pitch = max(-FAST, min(FAST, self.PULL * (high - look)))
            on = e is not None and abs(e.x - 0.5) < 0.008 + 0.13 * e.size and abs(e.y - 0.5) < 0.02 + 0.45 * e.size  # fmt: skip
            self.straight = False
            return Act(forward=size < 0.35, back=size > 0.7, left=self.side < 0, right=self.side > 0,
                       fire=on and not ally_in_the_way(seen), yaw=yaw, pitch=pitch)  # fmt: skip
        if self.hunt and t < self.hunt[0]:
            self.look = max(self.look, self.hunt[0])  # no looking around meanwhile
        else:
            self.hunt = None
        a = super().choose([], t, change)
        if self.hunt and self.blocked and t < self.away:  # a wall is in the way
            self.hunt = None
        far = [s for s in seen if s.ally and s.size < self.NEAR]
        if (
            self.FOLLOW
            and not self.hunt
            and far
            and not (self.blocked and t < self.away)
            and not self.around
        ):
            ally = min(far, key=lambda s: s.size)  # the farthest: he is going somewhere
            way = angles(ally.x, ally.y)[0]
            a = Act(forward=True, yaw=max(-FAST, min(FAST, 4 * way)))
            self.straight = (
                abs(way) < 5
            )  # walls are still noticed while walking straight at him
            self.look = max(self.look, t + 1.0)
        if self.hunt:
            way = self.hunt[1] - self.turned(then)[0]
            a = Act(forward=True, yaw=max(-FAST, min(FAST, 4 * way)))
            self.straight = abs(way) < 5
        elif self.blocked and t < self.away:
            self.around = None
        elif self.around or t > self.next_look:
            a = self.look_around(self.turned(then)[0], t)
        a.pitch = max(-90.0, min(90.0, -3 * self.turned(then)[1]))
        return a


def changed(before, now) -> float:
    """How much the middle of the picture moved (0..1). Without the weapon, the map and the texts at the edges."""
    if before is None:
        return 1.0
    h, w = now.shape[:2]
    box = slice(h // 5, h * 3 // 5), slice(w // 4, w * 3 // 4)
    return (
        float(abs(now[box].astype("int16") - before[box].astype("int16")).mean()) / 32
    )


def spin(seen, t, change=1.0) -> Act:
    return Act(fire=True, yaw=120.0)


class Walker:
    """The other simple player: walk, turn when blocked, always shoot."""

    def __init__(self):
        self.f = Fighter(1)

    def act(self, seen, t, change=1.0) -> Act:
        a = self.f.act([], t, change)
        a.fire = True
        return a
