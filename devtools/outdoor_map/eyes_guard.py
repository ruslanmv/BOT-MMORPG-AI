"""May she listen to the way eyes right now? The eyes always look; this decides whether their answer counts.

2026-12-28, live: among rocks they called 48 and 64 % of all ways closed (in their test 10 % were), she turned back and forth and climbed
21 times instead of 6. So an answer does not count
- when it calls all three ways closed: that does not say where to go;
- in a place where too much is called closed: more than ``TOO_MUCH`` of the ways in the last ``LAST`` answers. It counts again below ``CALM``.
"""

from collections import deque

LAST, FEWEST = 20, 8
TOO_MUCH, CALM = 0.35, 0.20


class Guard:
    def __init__(self):
        self.last, self.quiet = deque(maxlen=LAST), False
        self.times, self.muted = 0, 0  # how often she stopped listening; answers that did not count

    def hear(self, said):
        """The answer if it counts, otherwise None."""
        if not said:
            return None
        closed = [bool(v["says_closed"]) for v in said["ways"].values()]
        self.last.append(sum(closed) / len(closed))
        share = sum(self.last) / len(self.last)
        if len(self.last) >= FEWEST:
            if not self.quiet and share > TOO_MUCH:
                self.quiet = True
                self.times += 1
            elif self.quiet and share < CALM:
                self.quiet = False
        if self.quiet or all(closed):
            self.muted += 1
            return None
        return said
