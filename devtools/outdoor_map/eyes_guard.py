"""May she listen to the way eyes right now? The eyes always look; this decides whether their answer counts.

2026-12-28, live: among rocks they called 48 and 64 % of all ways closed (in their test 10 % were), she turned back and forth and climbed
21 times instead of 6. How much is called closed does not show a mistake: in rocky land it is often true (tried twice, checks/WAY_EYES_PAIRS.md).
But **where she has walked is free**. So her own trail examines the eyes, all the time and without a detour (not passed in practice: off, it only counts):
- a way along her trail is never closed, whatever they say;
- when they call more than ``WRONG`` of the last ``LAST`` such ways closed, nothing they say counts until they are right about her trail again.
"""

import math

import numpy as np

LAST, FEWEST = 12, 4
WRONG, RIGHT = 0.40, 0.20
AHEAD = (4.0, 8.0)  # map pixels along the way: both places must be on her trail
WIDE = 2.5  # pixels beside her trail that still count as walked
JUMP = 15.0  # a teleport: another place, another trail


class Guard:
    def __init__(self):
        self.trail, self.known, self.quiet = [], {}, False  # known: (place, compass way) -> called closed
        self.times, self.muted, self.caught = 0, 0, 0  # stopped listening; answers that did not count; walked ways called closed  # fmt: skip

    def walked(self, pos) -> None:
        if self.trail and math.dist(pos, self.trail[-1]) > JUMP:
            self.forget()
        if not self.trail or math.dist(pos, self.trail[-1]) >= 1.0:
            self.trail.append((float(pos[0]), float(pos[1])))
            del self.trail[:-1500]

    def forget(self) -> None:
        self.trail.clear()
        self.known.clear()
        self.quiet = False

    def free(self, pos, way) -> bool:
        """Has she walked this way from here?"""
        t = np.array(self.trail).reshape(-1, 2)
        a = math.radians(way)
        ahead = [(pos[0] + d * math.sin(a), pos[1] - d * math.cos(a)) for d in AHEAD]
        return len(t) > 0 and all(np.hypot(*(t - p).T).min() <= WIDE for p in ahead)

    def hear(self, said, pos, cam, learn=True):
        """The answer with her own trail taken out, or None when it does not count."""
        if not said:
            return None
        ways = {}
        for side, v in said["ways"].items():
            shut = bool(v["says_closed"])
            if self.free(pos, cam + side):
                if learn:
                    # one answer for a place and way: standing still is no new examination
                    key = (int(pos[0] // 6), int(pos[1] // 6), round((cam + side) / 45) % 8)
                    self.caught += shut and not self.known.get(key, False)
                    self.known.pop(key, None)
                    self.known[key] = shut
                    while len(self.known) > LAST:
                        del self.known[next(iter(self.known))]
                shut = False
            ways[side] = {**v, "says_closed": shut}
        if len(self.known) >= FEWEST:
            wrong = sum(self.known.values()) / len(self.known)
            if not self.quiet and wrong > WRONG:
                self.quiet = True
                self.times += 1
            elif self.quiet and wrong < RIGHT:
                self.quiet = False
        if self.quiet:
            self.muted += 1
            return None
        return {**said, "ways": ways}
