"""Pixel-only research policy for the local Xonotic harness. Returns fighter.Act.

Thresholds are starting hypotheses for practice, not calibrated values.
Use one Motor per stream and reset it at each new match.
"""

import math
import time
from dataclasses import dataclass
from typing import Optional

import torch
from torch.nn import functional as F

from .. import fighter
from .vision import Prediction

FIRE_TEAM_CONFIDENCE = 0.95


@dataclass(frozen=True)
class Detection:
    x: float
    y: float
    w: float
    h: float
    confidence: float
    enemy: float  # conditional on a player being present

    def covers_center(self, padding: float) -> bool:
        return (
            abs(self.x - 0.5) <= self.w / 2 + padding
            and abs(self.y - 0.5) <= self.h / 2 + padding
        )

    def on_the_way(self, there: tuple, padding: float) -> bool:
        """In or near the box between the crosshair of the picture (its middle) and where it is when the shot leaves."""
        (x0, x1), (y0, y1) = sorted((0.5, there[0])), sorted((0.5, there[1]))
        w, h = self.w / 2 + padding, self.h / 2 + padding
        return x0 - w <= self.x <= x1 + w and y0 - h <= self.y <= y1 + h


def decode(raw: torch.Tensor, own_team: int) -> Optional[list]:
    """Decode local maxima. The red/blue convention is red=0, blue=1."""
    center = raw[0].sigmoid()
    enemy_prob = raw[1:3].softmax(0)[1 - own_team]
    # Suppress duplicate centers separately so a slightly stronger enemy
    # cannot suppress an adjacent ally or ambiguous player in the fire lane.
    opponent = enemy_prob >= FIRE_TEAM_CONFIDENCE
    groups = torch.stack((center * opponent, center * ~opponent))
    peaks = F.max_pool2d(groups, 3, 1, 1)
    peaks = torch.where(opponent, peaks[0], peaks[1])
    indices = ((center >= 0.30) & (center == peaks)).nonzero()
    # Too many plausible players means the image is ambiguous. Fail closed.
    if len(indices) > 16:
        return None
    out = []
    height, width = center.shape
    for v, u in indices.tolist():
        cell = raw[:, v, u]
        enemy = float(enemy_prob[v, u])
        dx, dy, w, h = cell[3:7].sigmoid().tolist()
        out.append(
            Detection(
                (u + dx) / width, (v + dy) / height, w, h, float(center[v, u]), enemy
            )
        )
    return out


def overlaps(a: Detection, b: Detection) -> bool:
    return abs(a.x - b.x) < (a.w + b.w) * 0.35 and abs(a.y - b.y) < (a.h + b.h) * 0.35


def camera_error(x: float, y: float) -> tuple:
    return fighter.angles(x, y)


class Motor:
    MAX_AGE = 0.120
    RESET_GAP = 0.250

    def __init__(self, seed: int = 0, aim: float = 0.65, fire: float = 0.80):
        """`aim`, `fire`: how sure the eyes must be that somebody is there before we turn to them, and before we shoot.
        Which side they are on has its own, fixed mark. Everybody from 0.30 on who may be an ally blocks the shot,
        so lower marks never make an ally easier to overlook."""
        if not 0.30 <= aim <= fire <= 1:
            raise ValueError("0.30 <= aim <= fire <= 1")
        self.seed, self.aim, self.fire = seed, aim, fire
        self.walk = fighter.Sharp(seed)
        self.reset()

    def reset(self):
        self.state = None
        self.previous = fighter.Act()
        self.stamp = None
        self.team = None
        self.target = None
        self.looked = False  # the last picture itself showed the target as an enemy
        self.view = []  # everybody found in the last picture, for the videos
        self.walk.new_life()

    def neutral(self, stamp: float, dead: bool = False):
        """Let go of everything. Unless we died we still know how far up or down we look, and level the view later."""
        walk = self.walk
        tilt, asked, facing = walk.tilt, walk.asked, walk.facing
        self.reset()
        if not dead:
            walk.tilt, walk.asked, walk.facing = tilt, asked, facing
            walk.stopped(stamp)
        return self.previous

    def step(self, model, picture, stamp: float, change: float = 1.0):
        """One normalized batch of one frame, stamped with time.perf_counter at capture."""
        now = time.perf_counter()
        if not 0 <= now - stamp <= self.MAX_AGE:
            return self.neutral(stamp)
        if self.stamp is not None and not 0 < stamp - self.stamp <= self.RESET_GAP:
            return self.neutral(stamp)
        elapsed = 0 if self.stamp is None else stamp - self.stamp
        motion = picture.new_tensor(
            [
                [
                    elapsed / 0.1,
                    self.previous.yaw / fighter.FAST,
                    self.previous.pitch / fighter.FAST,
                ]
            ]
        )
        with torch.inference_mode():
            result = model(picture, motion, self.state)
            action = self.decide(result, stamp, change)
        if time.perf_counter() - stamp > self.MAX_AGE:
            return self.neutral(stamp)
        return action

    def decide(self, out: Prediction, stamp: float, change: float = 1.0):
        """Controller seam for testing decoded model evidence without a game."""
        if not all(bool(t.isfinite().all()) for t in out):
            return self.neutral(stamp)
        live = float(out.screen[0].softmax(0)[0])
        confidence, index = out.team[0].softmax(0).max(0)
        team = int(index)
        if live < 0.90 or team == 2 or float(confidence) < 0.90:
            return self.neutral(stamp, dead=int(out.screen[0].argmax()) == 1)
        if self.team is not None and self.team != team:
            return self.neutral(stamp)
        local = decode(out.local[0], team)
        fused = decode(out.fused[0], team)
        if local is None or fused is None:
            return self.neutral(stamp)
        self.view = fused
        self.team, self.state, self.stamp = team, out.memory.detach(), stamp
        options = [
            d
            for d in fused
            if d.confidence >= self.aim and d.enemy >= 0.85 and d.h >= 0.03
        ]
        if not options:
            self.target, self.looked = None, False
            self.previous = self.walk.act([], stamp, change)
            return self.previous

        def priority(d: Detection) -> float:
            continuity = 0.12 if self.target and overlaps(d, self.target) else 0
            return (
                d.confidence * d.enemy
                + 0.3 * d.h
                - math.hypot(d.x - 0.5, d.y - 0.5)
                + continuity
            )

        target = max(options, key=priority)
        before = self.walk.track if self.looked else None
        self.target = target
        # Movement and the aim that moves along with the target are the repository's; the trigger is decided here.
        seen = fighter.Seen(False, target.x, target.y, target.h)
        action = self.walk.act([seen], stamp, change)
        # Two looks before a shot: the same enemy, in the same direction, a moment ago. The direction is compared and not
        # the place in the picture, because the view turns between two looks; the crosshair must be on him in this one.
        confirmed = self.walk.same(before)
        shown = [  # by this picture itself, not only by the memory
            d
            for d in local
            if d.enemy >= FIRE_TEAM_CONFIDENCE
            and d.confidence >= self.fire
            and overlaps(d, target)
        ]
        self.looked = bool(shown)
        hits, there = self.walk.shot(stamp)
        current = bool(shown) and hits
        blocked = any(
            d.enemy < FIRE_TEAM_CONFIDENCE and d.on_the_way(there, 0.035)
            for d in local + fused
        )
        clear = (
            current
            and target.enemy >= FIRE_TEAM_CONFIDENCE
            and target.confidence >= self.fire
            and not blocked
        )
        action.fire = confirmed and clear
        self.previous = action
        return action
