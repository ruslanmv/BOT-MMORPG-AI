"""Leave room for an enemy before it notices her: the rule of the passed test (README.md), for the walking explorer.

    room = Berth()
    room.look(now, pos, bars)             # every look; bars: compass ways of the health bars found, pos in map pixels
    ways = room.keep(now, pos, ways)      # the ways that don't lead towards a remembered one; all of them when none is left

It only leaves ways out. It never presses a key and never calls a way safe: water, rocks and walls are still the explorer's own to check.
"""

from __future__ import annotations

import math

GUESS_PX = 10.0  # how far the enemy is: a bar does not say
ROOM_PX, STEP_PX, REMEMBER_S, MOST = 16.0, 6.0, 60.0, 12


class Berth:
    def __init__(self, looks: int = 1):
        """``looks``: bars on so many looks in a row before it counts. 1 passed the test; 2 when more than 1 look in 50 shows a bar that is not there."""
        self.looks, self.row, self.spots = looks, 0, []

    def look(self, now: float, pos, bars) -> bool:
        """True: somebody new to stay away from, choose the way again now."""
        self.row = self.row + 1 if bars else 0
        if not bars or self.row < self.looks:
            return False
        for w in bars:
            a = math.radians(w)
            self.spots.append((pos[0] + math.sin(a) * GUESS_PX, pos[1] - math.cos(a) * GUESS_PX, now + REMEMBER_S))  # fmt: skip
        self.spots = self.spots[-MOST:]
        return True

    def towards(self, now: float, pos, way: float) -> bool:
        a = math.radians(way)
        x, y = pos[0] + math.sin(a) * STEP_PX, pos[1] - math.cos(a) * STEP_PX
        for sx, sy, till in self.spots:
            there = math.hypot(x - sx, y - sy)
            if now < till and there < ROOM_PX and there < math.hypot(pos[0] - sx, pos[1] - sy):  # fmt: skip
                return True
        return False

    def keep(self, now: float, pos, ways) -> list:
        return [w for w in ways if not self.towards(now, pos, w)] or list(ways)

    def fresh(self) -> None:
        """After a teleport: another place."""
        self.row, self.spots = 0, []
