"""May she listen to the way eyes right now? The eyes always look; this decides whether their answer counts.

2026-12-28, live: among rocks they called 48 and 64 % of all ways closed (in their test 10 % were), she turned back and forth and climbed
21 times instead of 6. Much closed alone is no mistake: in rocky land it is often true. So she stops listening only when both hold:
more than ``TOO_MUCH`` of the ways in the last ``LAST`` answers were called closed, and she found no new ground for ``STALE_S`` seconds.
She listens again after ``FRESH`` new squares, or when less than ``CALM`` is called closed.
"""

from collections import deque

LAST, FEWEST = 20, 8
TOO_MUCH, CALM = 0.35, 0.20
STALE_S, FRESH = 10.0, 2


class Guard:
    def __init__(self):
        self.last, self.quiet = deque(maxlen=LAST), False
        self.times, self.muted, self.since = 0, 0, 0.0  # how often she stopped listening; answers that did not count  # fmt: skip

    def hear(self, said, now, news):
        """The answer if it counts, otherwise None. ``news``: the times at which she found a new square."""
        if not said:
            return None
        closed = [bool(v["says_closed"]) for v in said["ways"].values()]
        self.last.append(sum(closed) / len(closed))
        share = sum(self.last) / len(self.last)
        if self.quiet:
            fresh = sum(t > self.since for t in news[-FRESH:])
            if share < CALM or fresh >= FRESH:
                self.quiet = False
        elif len(self.last) >= FEWEST and share > TOO_MUCH and now - (news[-1] if news else 0.0) > STALE_S:  # fmt: skip
            self.quiet, self.since = True, now
            self.times += 1
        if self.quiet:
            self.muted += 1
            return None
        return said
