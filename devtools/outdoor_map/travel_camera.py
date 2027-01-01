"""Forward framing on an ordered trail. Pure geometry and feedback, no input."""

from __future__ import annotations

import math
from dataclasses import dataclass

from camera import COUNTS_PER_DEGREE, counts, signed


def road_heading(path, index):
    """Look through a bend. Keep a useful baseline at the very last point."""
    end = min(index + 9, len(path) - 1)
    start = max(0, min(index - 2, end - 7))
    dx = path[end][0] - path[start][0]
    dy = path[end][1] - path[start][1]
    if not (dx or dy):
        raise ValueError("no road direction")
    return math.degrees(math.atan2(dx, -dy)) % 360


@dataclass(frozen=True)
class Framing:
    aim: float
    dx: int = 0
    stationary: bool = False

    @property
    def yaw(self):
        return self.dx / COUNTS_PER_DEGREE

    @property
    def duration(self):
        # The host eases both ends of a mouse move. Walking turns use its
        # shorter built-in interpolation. Leave vertical framing untouched.
        return 0.28 + abs(self.yaw) / 123 if self.stationary else 0.0


class FollowCamera:
    """Track road curvature independently of the short lateral steering target."""

    def __init__(self):
        self.aim = self.last = self.forward = None
        self.pending = None
        self.tracking = None
        self.last_yaw = 0.0
        self.last_turn = -math.inf
        self.estimate = None

    def stabilize(self, measured):
        """Correct the last acknowledged motion gradually across compass glitches."""
        if self.estimate is None:
            self.estimate = measured
        else:
            change = signed(measured - self.estimate)
            correction = max(-3.0, min(3.0, 0.28 * change))
            self.estimate = (self.estimate + correction) % 360
        return self.estimate

    def sent(self, frame, observed, t):
        """Only arm feedback after the helper acknowledges the actual counts."""
        if frame.dx:
            if self.estimate is not None:
                self.estimate = (self.estimate + frame.yaw) % 360
            self.last_turn, self.last_yaw = t, frame.yaw
            if frame.stationary:
                self.pending = observed, frame.yaw
                self.tracking = None
            else:
                # Accumulate small corrections until they exceed compass noise.
                origin, total = self.tracking or (observed, 0)
                if total * frame.yaw < 0:
                    origin, total = observed, 0
                self.tracking = origin, total + frame.yaw

    def plan(self, path, index, forward, cam, observed, t):
        if not all(math.isfinite(a) for a in (cam, observed, t)):
            raise ValueError("invalid view")
        if self.pending:
            before, yaw = self.pending
            # The predicted View has already advanced. A raw compass still
            # pointing the old way must never trigger a second blind sweep.
            if abs(signed(observed - before)) < abs(yaw) * 0.35:
                raise ValueError("camera pan unconfirmed")
            self.pending = None
        if self.tracking:
            origin, total = self.tracking
            if signed(observed - origin) * math.copysign(1, total) >= 6:
                self.tracking = None
            elif abs(total) >= 32:
                raise ValueError("walking turns unconfirmed")
        target = road_heading(path, index)
        if self.forward != forward:
            self.aim = target
            self.forward = forward
        else:
            dt = max(0.0, t - self.last)
            response = 1 - math.exp(-dt / 0.52)
            self.aim = (self.aim + response * signed(target - self.aim)) % 360
        self.last = t
        error = signed(self.aim - cam)
        if abs(error) > 48:
            # A single slow sweep through a U-turn, with slight undershoot
            # to avoid whipping back if the game sensitivity is high.
            return Framing(self.aim, counts(0.95 * error), True)
        reversing = error * self.last_yaw < 0 and t - self.last_turn < 1.3
        if abs(error) < (15 if reversing else 9) or t - self.last_turn < 0.45:
            return Framing(self.aim)
        step = math.copysign(min(14, abs(error) * 0.62), error)
        return Framing(self.aim, counts(step))
