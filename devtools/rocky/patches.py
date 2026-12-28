"""What she remembers of rocks. Drop-in for ``detect.Blocked`` in the walking explorer (same ``add``, ``near``, ``blocked``).

    walls = Patches(clock, patch=15.0)      # two climbs within 15 pixels: the whole patch is closed for 3 minutes
    walls = Patches(clock, near_px=20.0)    # one wall counts farther around
    walls = Patches(clock, back_px=10.0)    # after a climb first back along her own trail

A closed patch costs a way as much as a known wall. It forbids nothing: with rocks on every side the least bad way is still taken.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
import detect  # noqa: E402

CLOSED_S, STONE_PX, ROOM_PX, STEP_PX = 180.0, 4.0, 11.0, 6.0


def _to(way: float):
    a = math.radians(way)
    return np.array([math.sin(a), -math.cos(a)])


class Patches(detect.Blocked):
    def __init__(self, clock, near_px: float = 10.0, patch: float = 0.0, back_px: float = 0.0):  # fmt: skip
        super().__init__(near_px)
        self.clock, self.patch, self.back_px = clock, patch, back_px
        self.met, self.trail, self.back = [], [], None

    def add(self, pos, way_deg: float) -> None:
        super().add(pos, way_deg)
        now, pos = self.clock(), np.asarray(pos, float)
        self.met = [m for m in self.met if now - m[0] < CLOSED_S]
        self.met.append((now, pos + _to(way_deg) * STONE_PX))
        if self.back_px:
            old = next((p for p in reversed(self.trail) if np.linalg.norm(p - pos) >= self.back_px), None)  # fmt: skip
            self.back = None if old is None else (pos, old, now + 15.0)

    def closed(self) -> list:
        """The stones of patches: each has another one near it. ``patch`` above a million: every stone met."""
        now = self.clock()
        live = [p for t, p in self.met if now - t < CLOSED_S]
        return [p for i, p in enumerate(live) if self.patch > 1e6 or any(i != k and np.linalg.norm(p - q) < self.patch for k, q in enumerate(live))]  # fmt: skip

    def blocked(self, pos, way_deg: float, wide: float = 50.0) -> bool:
        pos = np.asarray(pos, float)
        if self.back_px and (not self.trail or np.linalg.norm(self.trail[-1] - pos) > 1):  # fmt: skip
            self.trail = [*self.trail[-400:], pos.copy()]
        if super().blocked(pos, way_deg, wide):
            return True
        if self.back is not None:
            hit, old, till = self.back
            if self.clock() > till or np.linalg.norm(pos - hit) >= self.back_px:
                self.back = None
            elif float(_to(way_deg) @ (old - pos)) < 0.5 * np.linalg.norm(old - pos):
                return True
        if self.patch:
            step = pos + _to(way_deg) * STEP_PX
            for p in self.closed():
                there = np.linalg.norm(step - p)
                if there < ROOM_PX and there < np.linalg.norm(pos - p):
                    return True
        return False
