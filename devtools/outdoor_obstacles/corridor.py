"""Offline gap proposals from Advice.advice() during a short camera sweep.

Use a new Scan per continuously tracked map and layer. No keys, distances, or
claims about real walkability. See CORRIDOR.md for assumptions and tests.
"""

from __future__ import annotations

import math
from typing import Optional

STEP = 15  # degrees, a third of the space between model outputs
MAX_ERROR = 4  # don't snap two nearly identical views to different sectors
WINDOW_S, DRIFT_PX = 3.0, 2.0
REJECT_S, REJECT_PX = 45.0, 12.0
MAX_CLOSED = 0.20  # conservative design value, not a calibrated probability


def _distance(a, b):
    return abs((a - b + 180) % 360 - 180)


class Scan:
    """One offline observer. Times are frame timestamps, positions minimap pixels."""

    def __init__(self):
        self.last = -math.inf
        self.failed = []
        self._clear()

    def _clear(self):
        self.views = []
        self.previous = None
        self.anchor = None

    def reject(self, at, way):
        """Mark a confirmed failed approach at the last frame, never a prediction."""
        if self.views and len(at) == 2 and all(map(math.isfinite, (*at, way))):
            self.failed.append((self.last, tuple(at), way))

    def suggest(self, t, at, camera, advice, goal, *, excluded) -> Optional[int]:
        """World bearing clockwise from north, or None to abstain.

        excluded must contain the world headings ruled out by the independent
        checks (water, cliff, threats, etc.), in 45-degree sectors. None if
        those checks are unavailable. A missing view cancels the sweep.
        """
        if not math.isfinite(t) or t <= self.last:
            return None
        self.last = t
        self.failed = [f for f in self.failed if t - f[0] <= REJECT_S]
        hazards = list(excluded) if excluded is not None else []
        ways = advice.get("ways") if isinstance(advice, dict) else None
        if (
            not isinstance(ways, dict)
            or at is None
            or len(at) != 2
            or excluded is None
            or camera is None
            or goal is None
            or not all(map(math.isfinite, (*at, camera, goal, *hazards)))
        ):
            self._clear()
            return None

        self.views = [v for v in self.views if t - v[0] <= WINDOW_S]
        if not self.views or math.dist(at, self.anchor) > DRIFT_PX:
            self._clear()
            self.anchor = tuple(at)
        heading = round(camera / STEP) * STEP
        if _distance(heading, camera) > MAX_ERROR:
            return None

        scores = {}
        for offset in (-45, 0, 45):
            # Also accept JSON-decoded keys from a private offline replay.
            vote = ways.get(offset, ways.get(str(offset)))
            score = vote.get("closed") if isinstance(vote, dict) else None
            if type(score) not in (int, float) or not 0 <= score <= 1:
                self._clear()
                return None
            scores[(heading + offset) % 360] = (
                score if vote.get("says_closed") is False else 1.0
            )
        self.views.append((t, scores))

        hazards.extend(w for _, p, w in self.failed if math.dist(p, at) <= REJECT_PX)
        clear = {}
        for w in range(0, 360, STEP):
            if any(_distance(w, h) <= 22.5 for h in hazards):
                continue
            votes = [s[w] for _, s in self.views if w in s]
            if len(votes) >= 2 and max(votes) <= MAX_CLOSED:
                clear[w] = max(votes)

        # Only the centre needs a vote in the latest view. Both flanks
        # must have recent support from actual views, never interpolation.
        costs = {}
        for w in scores:
            band = [(w + d) % 360 for d in (-STEP, 0, STEP)]
            if all(a in clear for a in band):
                costs[w] = max(clear[a] for a in band) + _distance(w, goal) / 180
        if not costs:
            return None
        best = min(costs, key=costs.get)
        if self.previous is not None:
            near = min(costs, key=lambda w: _distance(w, self.previous))
            if (
                _distance(near, self.previous) <= STEP
                and costs[near] <= costs[best] + 0.1
            ):
                best = near
        self.previous = best
        return best
