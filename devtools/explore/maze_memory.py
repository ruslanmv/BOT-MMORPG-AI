"""The explore engine's memory: a map it builds itself, and the choices made from it (docs/explore-engine.md).

Input is only what the player can know: at every place an embedding of the picture, which ways look open, and how far it
thinks it moved. No positions, no maze layout, no path finder. A place seen before is recognised when it looks alike AND
the estimated position fits; recognising it also corrects the position estimate (loop closure).

It never gives up: eyes miss an open way now and then, so when every way it knows is tried, it looks again. It goes back
to the places it looked at least, tries shut ways once more, and at last the sides that never looked open.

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
# the same place with one side changed: closer than usual, and the three other sides still alike (check mazes: 84% of
# such places known, a neighbour taken for one 1 in 800)
SAME_SPOT, SIDE = 0.5, 0.40
SURE, CLEAR = (
    0.75,
    0.06,
)  # to doubt its own position; two places must agree before it acts


@dataclass
class Place:
    emb: np.ndarray
    pos: np.ndarray  # where the engine thinks it is (corridors), its own estimate
    ways: Dict[int, Optional[int]] = field(
        default_factory=dict
    )  # direction -> place, None = not tried yet
    closed: Set[int] = field(default_factory=set)
    failed: Dict[int, int] = field(
        default_factory=dict
    )  # direction -> how often walking that way did not work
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
        self.checked = (
            False  # looked at the best matches once more since the map last grew
        )
        self.route: List[int] = []  # the planned places, for the log and the video
        self.log: List[dict] = []
        self.sure = 0  # places on the map when it last knew for certain where it was
        self.hints = []  # (place, offset): one match says it is elsewhere, a second one must agree
        self.seen_shut = 0  # known ways it saw closed before walking into them
        self.jumped: Optional[int] = None  # where it last found itself again
        self.fooled: set = (
            set()
        )  # lookalikes it once took for the place it was at: never jump there again
        self.found_again = 0  # how often it was lost and noticed

    # ------------------------------------------------------------------ building the map
    def _find(self, emb) -> Optional[int]:
        best, who = -1.0, None
        for i, p in enumerate(self.places):
            if np.linalg.norm(p.pos - self.pos) <= self.near:
                s = float(p.emb @ emb)
                if s >= self.alike and s > best:
                    best, who = s, i
        if (
            who is None and len(emb) % 4 == 0
        ):  # one side may have changed: a wall where the way was open
            for i, p in enumerate(self.places):
                if np.linalg.norm(p.pos - self.pos) <= SAME_SPOT:
                    s = float(
                        np.sort(self._sides(p.emb, emb))[1]
                    )  # the worst of the three best sides
                    if s >= SIDE and s > best:
                        best, who = s, i
        return who

    @staticmethod
    def _sides(a, b) -> np.ndarray:
        """How alike two looks around are, side by side."""
        a, b = a.reshape(4, -1), b.reshape(4, -1)
        n = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
        return (a * b).sum(1) / np.maximum(n, 1e-9)

    def _now_shut(self, i: int, emb, openings):
        """A known way that no longer looks open, and that side looks different: it was closed since."""
        p = self.places[i]
        if len(emb) % 4:
            return
        for d, s in enumerate(self._sides(p.emb, emb)):
            if p.ways.get(d) is not None and d not in openings and s < self.alike:
                j = p.ways[d]
                p.closed.add(d)
                self.places[j].closed.add(BACK[d])
                self.seen_shut += 1

    def _lost(self, emb) -> Optional[int]:
        """The known place this must really be, although the position says otherwise: a wrong move went unnoticed.
        Very alike, and clearly more than every other place."""
        s = [float(p.emb @ emb) for p in self.places]
        if len(s) < 2:
            return None
        second, first = np.sort(s)[-2:]
        i = int(np.argmax(s))
        sure = first >= SURE and first - second >= CLEAR
        return i if sure and i not in self.fooled else None

    def _forget(self, since: int):
        """Drop the places added from index ``since`` on: they were drawn at the wrong spot. It will see them again."""
        self.places = self.places[:since]
        for p in self.places:
            p.ways = {
                d: None if j is not None and j >= since else j
                for d, j in p.ways.items()
            }
        self.not_it = {i for i in self.not_it if i < since}

    def arrive(self, emb, openings, moved) -> int:
        emb = _unit(emb)
        self.pos = self.pos + np.asarray(moved, float)
        i, known = self._find(emb), True
        k = self._lost(emb) if i is None else None
        if k is not None and k < self.sure:
            off = self.places[k].pos - self.pos
            if any(q != k and np.linalg.norm(off - o) < 0.6 for q, o in self.hints):
                self._forget(self.sure)
                self.pos, self.came, i = self.places[k].pos.copy(), None, k
                self.found_again += 1
                if self.jumped not in (
                    None,
                    k,
                ):  # it corrects itself again: the last time it was a lookalike
                    self.fooled.add(self.jumped)
                self.jumped = k
            else:
                self.hints.append((k, off))
        if i is None:
            known, i = False, len(self.places)
            self.places.append(Place(emb, self.pos.copy()))
            self.checked = False
        else:
            self.places[i].visits += 1
            self._now_shut(i, emb, openings)
            self.pos = self.places[i].pos.copy()  # recognised: the drift is gone
        for d in openings:
            self.places[i].ways.setdefault(d, None)
        if self.came is not None:
            j, d = self.came
            self.places[j].ways[d] = i
            self.places[i].ways[BACK[d]] = j
            self.places[j].closed.discard(d)  # it is open after all
            self.places[i].closed.discard(BACK[d])
        self.at, self.came = i, None
        if known:
            self.sure, self.hints = len(self.places), []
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

    def expected(self) -> Optional[int]:
        """The place the way just taken leads to, when the map already knows it."""
        return (
            None
            if self.came is None
            else self.places[self.came[0]].ways.get(self.came[1])
        )

    def confirm(self, look) -> bool:
        """One glance ahead instead of four: is this the place the map expects? True = arrived there."""
        k = self.expected()
        if k is None:
            return False
        way, look = self.came[1], _unit(look)
        part = _unit(self.places[k].emb.reshape(-1, len(look))[way])
        if float(part @ look) < self.alike:
            return False
        self.places[k].visits += 1
        self.pos, self.at, self.came = self.places[k].pos.copy(), k, None
        self._note("place recognised")
        return True

    def snapshot(self, t: float, way, why: str) -> dict:
        """The whole map as one line for the film: only what the player itself knows."""
        return {"t": round(t, 2), "event": "map", "at": self.at, "why": why, "way": way, "route": list(self.route),
                "goal": self.goal_place(), "told": self.goal is not None,
                "places": [{"pos": [round(float(v), 2) for v in p.pos], "ways": {str(d): j for d, j in p.ways.items()},
                            "closed": sorted(p.closed), "visits": p.visits} for p in self.places]}  # fmt: skip

    def blocked(self):
        """The way just taken is closed: remember that (both directions) and stay where we were."""
        j, d = self.came
        k = self.places[j].ways.get(d)
        for i, way in ((j, d), (k, BACK[d])):
            if i is not None:
                p = self.places[i]
                p.closed.add(way)
                p.failed[way] = p.failed.get(way, 0) + 1
        self.came = None
        self._note("path blocked")

    # ------------------------------------------------------------------ choosing
    def set_goal(self, emb):
        self.goal, self.not_it, self.checked = _unit(emb), set(), False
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
        best, cost = None, float("inf")
        for i, r in ways.items():  # the nearest way nobody tried yet
            for d, j in self.places[i].ways.items():
                if j is None and d not in self.places[i].closed:
                    c = len(r) + 1.0
                    if (
                        target is not None
                    ):  # it knows where the destination is, only not how to get there
                        to = self.places[target].pos - self.places[i].pos - STEP[d]
                        c += float(np.abs(to).sum())
                    if c < cost:
                        best, cost = r + [d], c
        if (
            best is None and self.not_it and not self.checked
        ):  # everything seen: the destination was missed, so look at the best matches again
            self.not_it, self.checked = {self.at}, True
            target = self.goal_place()
            if target is not None and target in ways:
                return self._go(ways[target], "checking the best match again")
        if best is None:
            return self._go(*self._look_again(ways))
        return self._go(
            best, "new way" if len(best) == 1 else "going back to an untried way"
        )

    def _look_again(self, routes: Dict[int, List[int]]) -> Tuple[List[int], str]:
        """Every known way is tried, so something was missed. What was checked least comes first, then what is nearest."""
        found = []
        for i, r in routes.items():
            p = self.places[i]
            if r:  # going there shows all its sides again
                found.append((p.visits, len(r), r, "looking again for a missed way"))
            for d in range(4):
                if d in p.closed and d in p.ways:
                    found.append((p.failed.get(d, 0), len(r) + 1, r + [d], "trying a shut way again"))  # fmt: skip
                elif d not in p.ways:
                    n = p.visits + 1 + p.failed.get(d, 0)
                    found.append((n, len(r) + 1, r + [d], "trying a side that never looked open"))  # fmt: skip
        if not found:  # all four ways known and walked: only a step back is left
            return [
                next(iter(self.places[self.at].ways))
            ], "looking again for a missed way"
        _n, _far, dirs, why = min(found, key=lambda x: x[:2])
        return dirs, why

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
