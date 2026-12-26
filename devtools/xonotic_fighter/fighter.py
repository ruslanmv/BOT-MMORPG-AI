"""The short fixed fighting rule (docs/xonotic-team-fighter-task.md). It gets what is seen in the picture and answers with
keys and turning speed. In training the game's labels say what is seen; in a test the learned eyes do, nothing else."""

from __future__ import annotations

import random
from dataclasses import dataclass

DEG_X, DEG_Y = (
    53.1 * 2,
    36.9 * 2,
)  # what the picture shows, side to side and top to bottom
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
        self.look, self.turn, self.blocked, self.straight = 0.0, 0.0, False, False

    def act(self, seen: list, t: float, change: float = 1.0) -> Act:
        """`t`: seconds; `change`: how much the picture changed since the last one (0 = nothing: we walk into a wall)."""
        enemies = [s for s in seen if not s.ally]
        if t > self.change:
            self.side, self.change = -self.side, t + self.r.uniform(0.6, 1.6)
        if enemies:
            self.still = 0
            # the biggest one, and among equals the one nearest to the middle: less turning
            e = max(enemies, key=lambda s: s.size - 0.3 * abs(s.x - 0.5))
            dx, dy = (e.x - 0.5) * DEG_X, (e.y - 0.5) * DEG_Y
            on = abs(e.x - 0.5) < 0.02 + 0.25 * e.size and abs(e.y - 0.5) < 0.03 + 0.5 * e.size  # fmt: skip
            return Act(forward=e.size < 0.35, back=e.size > 0.7, left=self.side < 0, right=self.side > 0,
                       fire=on and not ally_in_the_way(seen), yaw=max(-FAST, min(FAST, 6 * dx)), pitch=max(-FAST, min(FAST, 5 * dy)))  # fmt: skip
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
