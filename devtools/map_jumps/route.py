"""Areas with a plan over several jumps: the shortest way over places she knows to one from which a waypoint not seen yet can be clicked.

As ``teleport.Areas``; only ``step_towards_new`` is another one. Until now it looked one jump ahead, took a hop only when it came nearer to the far waypoint, and tried each far waypoint once.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
import teleport as tp  # noqa: E402

AGAIN = 3  # so often a waypoint may be the goal of a way in vain (not found on the picture, not where it was thought)


def clickable(frm, to, spare: float = 0.0) -> bool:
    """Can ``to`` be clicked on the map that opens at ``frm``? ``spare``: she walks a little before the next jump."""
    x, y = np.subtract(to, frm) + tp.PLAYER
    d = float(np.hypot(*np.subtract(to, frm)))
    return 60 + spare < x <= 940 - spare and 20 + spare < y < 700 - spare and tp.NEAR + spare <= d <= tp.FAR - spare  # fmt: skip


class Areas(tp.Areas):
    def step_towards_new(self, points):
        """The first jump of the shortest way to a waypoint nobody has looked at yet. None when there is no way."""
        near = tp._near
        new = [q for q in self.pins if not near(q, self.places, tp.NEAR) and not near(q, self.refused, tp.SAME_PX)]  # fmt: skip

        def tried(q) -> int:
            return sum(np.hypot(*np.subtract(q, h)) < tp.SAME_PX for h in self.hopped)

        new = [q for q in new if tried(q) < AGAIN]
        # stepping stones: the waypoints she has been to, and those beside a place she knows (the first place of all is
        # where she stood at the start, no waypoint; the one beside it is often the only way back to the middle)
        beside = [q for q in self.pins if near(q, self.places, tp.NEAR) and not near(q, self.places[1:], tp.SAME_PX)]  # fmt: skip
        known = [p for p in self.places[1:] + beside if not near(p, self.refused, tp.SAME_PX)]  # fmt: skip
        here = {}  # known places on this map -> their pin
        for p in points:
            land = np.subtract(p, tp.PLAYER) + self.world
            for i, k in enumerate(known):
                if np.hypot(*(land - k)) < tp.SAME_PX and clickable(self.world, land):
                    here[i] = (p, land)
        first, todo = {i: i for i in here}, list(here)
        while todo and new:
            i = todo.pop(0)
            goals = [q for q in new if clickable(known[i], q)]
            if goals:
                # the one that stays clickable after a little walking, tried least
                goal = min(goals, key=lambda q: (tried(q), not clickable(known[i], q, 25.0)))  # fmt: skip
                self.hopped.append(goal)
                self._keep()
                return here[first[i]]
            for j, k in enumerate(known):
                if j not in first and clickable(known[i], k):
                    first[j] = first[i]
                    todo.append(j)
        return None
