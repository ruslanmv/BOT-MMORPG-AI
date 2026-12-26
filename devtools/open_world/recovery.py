"""Bounded, picture-only recovery for the M1 walking student.

Does not open a window. A host supplies frames, the learned proposal and
the action sink. Only the data collector has access to a teacher.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Walk:
    turn: float = 0.0
    longitudinal: int = 0  # -1 = reverse, 0 = idle, 1 = forward
    side: int = 0  # -1 = left, +1 = right
    jump: bool = False

    def keys(self):
        keys = set()
        if self.longitudinal:
            keys.add("w" if self.longitudinal > 0 else "s")
        if self.side:
            keys.add("d" if self.side > 0 else "a")
        if self.jump:
            keys.add("space")
        return keys


def walk_label(turn, needs_jump, backing):
    """Use the teacher's clean intent before injecting exploration noise."""
    forward = abs(turn) < 50 and not backing
    return Walk(
        max(-40.0, min(40.0, turn)),
        -1 if backing else int(forward),
        jump=bool(backing or (forward and needs_jump)),
    )


def marker_bearing(rgb, find_marker):
    """Use the repository walk.find_marker on the original image, before resizing."""
    marker = find_marker(rgb)
    if marker is None:
        return None
    height, width = rgb.shape[:2]
    focal = (height / 2) / math.tan(math.radians(72 / 2))
    return math.degrees(math.atan2(marker[0] - width / 2, focal))


class WalkSupervisor:
    """Finite recovery for offline Luanti trials. No map, pose or referee data."""

    def __init__(self, model, find_marker, clock=time.monotonic):
        self.model = model
        self.find_marker = find_marker
        self.clock = clock
        self.reset()

    def reset(self):
        self.strikes = 0
        self.mode = "start"
        self._clear_history()

    def _clear_history(self):
        self.model.reset_stream()
        self.previous = Walk()
        self.last = self.image = self.still_since = None
        self.recovery_at = None
        self.moving_since = None
        self.scan_since = None

    def commit(self, executed):
        self.previous = executed

    def step(self, image, send, permitted):
        """Never dispatch stale movement after inference has exhausted the budget."""
        if not permitted():
            return False
        command = self.propose(image)
        if not permitted():
            return False
        send(command)
        self.commit(command)
        return True

    def propose(self, image):
        from PIL import Image

        if self.mode == "stop":
            return Walk()
        if image.shape != (360, 640, 3) or image.dtype != np.uint8:
            raise ValueError("Expected 640 × 360 Luanti RGB capture")
        t = self.clock()
        if self.last is not None and not 0 < t - self.last <= 0.25:
            self._clear_history()
            self.last = t
            self.mode = "gap"
            return Walk()
        self.last = t
        # Always update short-term memory, including teacher/recovery frames.
        net_input = np.array(
            Image.fromarray(image).resize((160, 90), Image.Resampling.BILINEAR)
        )
        turn, walk, jump = self.model.stream(net_input)
        bearing = marker_bearing(image, self.find_marker)
        # Compare scenery either side of the avatar. Ignore HUD, sky and minimap.
        h, w = image.shape[:2]
        crop = image[h // 3 : h * 4 // 5 : 6, ::6].astype(np.int16)
        margin = w // 18
        strip = np.concatenate((crop[:, :margin], crop[:, -margin:]), axis=1)
        static = (
            self.image is not None and (np.abs(strip - self.image) > 12).mean() < 0.02
        )
        self.image = strip
        if self.recovery_at is None:
            pushing = self.previous.longitudinal > 0 and abs(self.previous.turn) < 8
            if pushing and static:
                self.moving_since = None
                if self.still_since is None:
                    self.still_since = t
                if t - self.still_since >= 0.6:
                    if self.strikes >= 2:
                        self.mode = "stop"
                    else:
                        self.recovery_at = t
                        self.strikes += 1
                    self.still_since = None
            else:
                self.still_since = None
                if pushing and not static:
                    if self.moving_since is None:
                        self.moving_since = t
                    if t - self.moving_since >= 1.0:
                        self.strikes = 0
                else:
                    self.moving_since = None
        if self.mode == "stop":
            return Walk()
        if self.recovery_at is not None:
            elapsed = t - self.recovery_at
            if elapsed < 0.6:
                self.mode = "back"
                return Walk(longitudinal=-1, jump=True)
            if elapsed < 1.4:
                self.mode = "sidestep"
                side = 1 if self.strikes == 1 else -1
                return Walk(6.0 * side, side=side)
            self.recovery_at = None
        if bearing is None and not walk and abs(turn) < 1:
            if self.scan_since is None:
                self.scan_since = t
            elif t - self.scan_since >= 3.0:
                self.mode = "stop"
                return Walk()
            self.mode = "scan"
            return Walk(12.0)
        self.scan_since = None
        self.mode = "follow"
        # Preserve a learned detour, even if it temporarily leads away from the goal.
        if not walk and abs(turn) < 1 and bearing is not None and abs(bearing) > 8:
            return Walk(max(-20.0, min(20.0, bearing)))
        return Walk(float(turn), int(walk), jump=bool(jump))
