"""The explore engine's memory: a map it builds itself, and the choices made from it (docs/explore-engine.md).

Input is only what the player can know: at every place an embedding of the picture, which ways look open, and how far it
thinks it moved. No positions, no maze layout, no path finder. A place seen before is recognised when it looks alike AND
the estimated position fits; recognising it also corrects the position estimate (loop closure).

    mem = Memory(); mem.arrive(emb, openings, moved=(0, 0))      # at the start
    way, why = mem.decide()                                       # 0-3 (east, west, north, south) or None
    mem.leave(way); mem.arrive(...)  or  mem.blocked()            # it got somewhere, or the way was closed
    mem.set_goal(goal_emb)                                        # a destination picture
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

STEP = ((1, 0), (-1, 0), (0, 1), (0, -1))
BACK = (1, 0, 3, 2)


@dataclass
class Place:
    emb: np.ndarray
    pos: np.ndarray  # where the engine thinks it is (corridors), its own estimate
    ways: Dict[int, Optional[int]] = field(
        default_factory=dict
    )  # direction -> place, None = not tried yet
    closed: Set[int] = field(default_factory=set)
    visits: int = 1


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-9)


class Memory:
    def __init__(
        self, alike: float = 0.80, near: float = 0.75, goal_alike: float = 0.80
    ):
        self.alike, self.near, self.goal_alike = alike, near, goal_alike
        self.places: List[Place] = []
        self.at: Optional[int] = None
        self.pos = np.zeros(2)
        self.came: Optional[Tuple[int, int]] = None  # (place, direction) it just left
        self.goal: Optional[np.ndarray] = None
        self.not_it: Set[int] = (
            set()
        )  # looked like the destination, but the run went on there
        self.route: List[int] = []  # the planned places, for the log and the video
        self.log: List[dict] = []

    # ------------------------------------------------------------------ building the map
    def _find(self, emb) -> Optional[int]:
        best, who = -1.0, None
        for i, p in enumerate(self.places):
            if np.linalg.norm(p.pos - self.pos) <= self.near:
                s = float(p.emb @ emb)
                if s >= self.alike and s > best:
                    best, who = s, i
        return who

    def arrive(self, emb, openings, moved) -> int:
        emb = _unit(emb)
        self.pos = self.pos + np.asarray(moved, float)
        i, known = self._find(emb), True
        if i is None:
            known, i = False, len(self.places)
            self.places.append(Place(emb, self.pos.copy()))
        else:
            self.places[i].visits += 1
            self.pos = self.places[i].pos.copy()  # recognised: the drift is gone
        for d in openings:
            self.places[i].ways.setdefault(d, None)
        if self.came is not None:
            j, d = self.came
            self.places[j].ways[d] = i
            self.places[i].ways[BACK[d]] = j
        self.at, self.came = i, None
        n = len(self.places[i].ways)
        what = (
            "place recognised"
            if known
            else "dead end"
            if n <= 1
            else "crossing"
            if n >= 3
            else "new place"
        )
        self._note(what)
        return i

    def leave(self, way: int):
        self.came = (self.at, way)

    def blocked(self):
        """The way just taken is closed: remember that (both directions) and stay where we were."""
        j, d = self.came
        self.places[j].closed.add(d)
        k = self.places[j].ways.get(d)
        if k is not None:
            self.places[k].closed.add(BACK[d])
        self.came = None
        self._note("path blocked")

    # ------------------------------------------------------------------ choosing
    def set_goal(self, emb):
        self.goal, self.not_it = _unit(emb), set()
        self._note("destination picture")

    def _like_goal(self, p: Place) -> float:
        """How much a place looks like the destination. One picture shows one way out of four: the best of them counts."""
        parts = p.emb.reshape(-1, len(self.goal))
        size = np.maximum(np.linalg.norm(parts, axis=1), 1e-9)
        return float(np.max(parts @ self.goal / size))

    def goal_place(self) -> Optional[int]:
        if self.goal is None or not self.places:
            return None
        s = [
            -1.0 if i in self.not_it else self._like_goal(p)
            for i, p in enumerate(self.places)
        ]
        i = int(np.argmax(s))
        return i if s[i] >= self.goal_alike else None

    def _routes(self) -> Dict[int, List[int]]:
        """Shortest known way (as directions) from here to every place it can reach on its own map."""
        out, q = {self.at: []}, deque([self.at])
        while q:
            i = q.popleft()
            for d, j in self.places[i].ways.items():
                if j is not None and d not in self.places[i].closed and j not in out:
                    out[j] = out[i] + [d]
                    q.append(j)
        return out

    def decide(self) -> Tuple[Optional[int], str]:
        ways, target = self._routes(), self.goal_place()
        if target is not None and target == self.at:
            # arriving ends the run; it is still going, so this place only looks like the destination
            self.not_it.add(self.at)
            self._note("looks like the destination, but is not it")
            target = self.goal_place()
        if target is not None and target in ways:
            return self._go(ways[target], "to the destination")
        best = None
        for i, r in ways.items():  # the nearest way nobody tried yet
            for d, j in self.places[i].ways.items():
                if (
                    j is None
                    and d not in self.places[i].closed
                    and (best is None or len(r) + 1 < len(best))
                ):
                    best = r + [d]
        if (
            best is None and self.not_it
        ):  # everything seen: the destination was missed, so look at the best matches again
            self.not_it = {self.at}
            target = self.goal_place()
            if target is not None and target in ways:
                return self._go(ways[target], "checking the best match again")
        if best is None:
            self.route = [self.at]
            return self._note("everything explored", None)
        return self._go(
            best, "new way" if len(best) == 1 else "going back to an untried way"
        )

    def _go(self, dirs: List[int], why: str):
        self.route, i = [self.at], self.at
        for d in dirs:
            i = self.places[i].ways.get(d)
            if i is None:
                break
            self.route.append(i)
        return self._note(why, dirs[0])

    def _note(self, why: str, way: Optional[int] = None):
        self.log.append({"at": self.at, "pos": [round(float(x), 2) for x in self.pos], "why": why, "way": way,
                         "route": list(self.route), "places": len(self.places)})  # fmt: skip
        return way, why
