"""Notice that the AI is stuck and try another way (an extra the player switches on, docs/teach-to-play.md).

Stuck means: it has held a walking key for four seconds and the picture around the middle hardly moves. The middle is
left out because the hero keeps running on the spot there. "Hardly" is measured against how much this game's picture
moves when the AI does walk, so it fits every game. Then it backs up, steps aside and goes on, each time another way.
It only uses keys the player taught this AI. After four tries without luck it stops trying and asks for help.
"""

from __future__ import annotations

from collections import deque
from typing import Any, List, Optional, Set

STUCK_S = 4.0
APART_S = 0.5  # pictures half a second apart are compared
STILL = 0.3  # of 255: less than this is standing still in any game (a walk over plain grass is only 0.7)
SHARE = 0.25  # and less than this share of a normal walk
TRIES = 4
FREE_S = 6.0  # moving this long again: the next time counts as a new problem
ASK = "I'm stuck. Please help me out of here, then let go."

_NAMES = {"forward": ("W", "Up"), "back": ("S", "Down"), "left": ("A", "Left"), "right": ("D", "Right"),
          "jump": ("Space", " ")}  # fmt: skip


def _find(which: str, learned: Set[str]) -> Optional[str]:
    return next((k for k in _NAMES[which] if k in learned), None)


class Unstuck:
    """Give it every picture; ``step`` answers with the keys to hold instead, or None when the AI should play on."""

    def __init__(self, learned: Set[str]):
        self.keys = {w: _find(w, set(learned)) for w in _NAMES}
        self.walk = {k for w in ("forward", "back", "left", "right") for k in _NAMES[w]}
        # without a way back or aside there is nothing to try
        self.able = any(self.keys[w] for w in ("back", "left", "right"))
        self.normal: "deque[float]" = deque(maxlen=60)
        self.reset()
        self.times = 0  # how often it got stuck, for the summary
        self.tries = 0
        self.gave_up = False

    def reset(self) -> None:
        """Paused or taken over: forget the pictures, not the count."""
        self.past: "deque" = deque()
        self.still_since: Optional[float] = None
        self.moving_since: Optional[float] = None
        self.plan: List[tuple] = []  # (until, keys)

    def person_helped(self) -> None:
        self.tries, self.gave_up = 0, False

    @staticmethod
    def _look(img: Any):
        import numpy as np

        g = np.asarray(img)[::3, ::3].astype(np.float32).mean(axis=2)
        h, w = g.shape
        edge = np.ones((h, w), bool)
        edge[h // 4 : h - h // 8, w * 3 // 10 : w * 7 // 10] = False
        return g[edge]

    def _moved(self, img: Any, now: float) -> Optional[float]:
        import numpy as np

        v = self._look(img)
        self.past.append((now, v))
        while len(self.past) > 1 and now - self.past[1][0] >= APART_S:
            self.past.popleft()
        t, old = self.past[0]
        if now - t < APART_S * 0.9 or old.shape != v.shape:
            return None
        return float(np.abs(v - old).mean())

    def _way_out(self, now: float) -> List[tuple]:
        side = "left" if self.tries % 2 else "right"
        side = self.keys[side] or self.keys["left"] or self.keys["right"]
        back, ahead, jump = self.keys["back"], self.keys["forward"], self.keys["jump"]
        longer = 0.6 + 0.4 * (self.tries // 2)  # later tries go further
        plan, t = [], now
        for seconds, keys in ((longer, {back}), (longer, {side}), (0.8, {ahead, side, jump if self.tries > 1 else None})):  # fmt: skip
            keys = {k for k in keys if k}
            if keys:
                t += seconds
                plan.append((t, keys))
        return plan

    def step(self, img: Any, holding: Set[str], now: float) -> Optional[Set[str]]:
        moved = self._moved(img, now)
        while self.plan and now >= self.plan[0][0]:
            self.plan.pop(0)
            self.still_since = None
        if self.plan:
            return set(self.plan[0][1])
        if not self.able or moved is None or not (set(holding) & self.walk):
            self.still_since = self.moving_since = None
            return None
        usual = sorted(self.normal)[len(self.normal) // 2] if len(self.normal) >= 20 else 0.0  # fmt: skip
        if moved >= max(STILL, SHARE * usual):
            self.normal.append(moved)
            self.still_since = None
            self.moving_since = now if self.moving_since is None else self.moving_since
            if now - self.moving_since >= FREE_S:
                self.tries, self.gave_up = 0, False
            return None
        self.moving_since = None
        self.still_since = now if self.still_since is None else self.still_since
        if self.gave_up or now - self.still_since < STUCK_S:
            return None
        if self.tries >= TRIES:
            self.gave_up = True
            return None
        if self.tries == 0:
            self.times += 1
        self.plan = self._way_out(now)
        self.tries += 1
        return set(self.plan[0][1])
