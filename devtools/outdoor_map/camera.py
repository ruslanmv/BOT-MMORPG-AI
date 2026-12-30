"""The one place for turning the camera: mouse counts per degree, and whether a turn really happened.

Measured in Genshin Impact: 11.2 over 186 turns (2026-12-27), 420 counts = 36 degrees (2026-12-29), so 11.5. Until 2026-12-29 six places used
11.5, 13, 14.4 and 16; with 16 she turned past an enemy by more than a third."""

from __future__ import annotations

COUNTS_PER_DEGREE = 11.5
VIEW = 80.0  # degrees the picture shows from left to right: a guess, good enough for "left, ahead, right"


def counts(degrees: float, per_degree: float = COUNTS_PER_DEGREE) -> int:
    return round(degrees * per_degree)


def bearing(x: float) -> float:
    """Degrees from straight ahead of a place in the picture (0..1 from the left)."""
    return (x - 0.5) * VIEW


def signed(a: float) -> float:
    return (a + 180) % 360 - 180


class Turner:
    """Closed loop: what was asked, what the heading says came of it. Learns the real counts per degree, slowly and within limits."""

    LEAST, MOST = 8.0, 18.0

    def __init__(self, per_degree: float = COUNTS_PER_DEGREE):
        self.per_degree, self.asked, self.fails, self.turns = per_degree, None, 0, 0

    def ask(self, degrees: float, heading) -> int:
        self.asked = (degrees, heading) if heading is not None else None
        self.turns += 1
        return counts(degrees, self.per_degree)

    def check(self, heading):
        """After the turn: degrees still missing, or None when nothing can be said."""
        if self.asked is None or heading is None:
            return None
        want, before = self.asked
        self.asked = None
        if abs(want) < 15 or abs(want) > 150:  # too small to measure, or it could have gone the other way round
            return None
        share = signed(heading - before) / want
        if share < 0.25:
            self.fails += 1
            return want
        self.fails = 0
        if 0.5 <= share <= 1.8:  # one reading is up to 12 degrees off: a fifth of the way at a time
            self.per_degree = min(self.MOST, max(self.LEAST, self.per_degree * (1 + 0.2 * (1 / share - 1))))  # fmt: skip
        return want * (1 - share)
