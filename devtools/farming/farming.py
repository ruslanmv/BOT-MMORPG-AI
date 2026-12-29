"""A round through the places where wanted things grow, only over ground she has walked herself. No keys, no pictures (dev only; README.md).

    f = Farm(visited, starts, spots)          # spots: [{"item", "pos"}] that are there now; positions in minimap pixels of one saved map
    f = from_map("<map>.json", places, area, wants, now)
    f.start(now, pos, minutes=5)              # {"ok", "why", "stops", "items", "minutes"}
    f.next_target(now, pos)                   # the point to walk to at this think step, or None: finished, or nothing to do
    f.arrived()  f.failed()                   # the caller may also say so itself: picked it up / cannot get there

"Don't know" is an answer: with fewer than ``LEAST`` places to go to there is no round."""

from __future__ import annotations

import json
import math
import sys
from heapq import heappop, heappush
from pathlib import Path

import numpy as np

LEAST = 3  # places a round needs
SPEED = 2.0  # minimap pixels a second (BOT, 2026-12-28)
PICK_S = 4.0  # to stop, look and press
STEP, JOIN, GAP, BESIDE, SAME = 6.0, 5.0, 20.0, 8.0, 3.5
CUT, CUT_COST = (
    14.0,
    1.3,
)  # from one of her trails to another one this near; dearer, because nobody walked just there
BACK = 1.2  # walking a trail against the way it was walked: it may have been a drop
MOST = 40  # places looked at for one round


class Ground:
    """Her own trails as a net: where she has walked, she can walk again, more surely in the same direction."""

    def __init__(self, visited, starts=(0,)):
        cut, pts, edges, last, spot = set(starts), [], {}, None, {}
        for i, p in enumerate(
            visited
        ):  # a place she comes back to is one point, so the net grows with the land, not with the hours
            p = np.asarray(p, float)
            if i in cut or (last is not None and np.linalg.norm(p - pts[last]) >= GAP):
                last = None
            elif last is not None and np.linalg.norm(p - pts[last]) < STEP:
                continue
            c = (p // STEP).astype(int)
            near = [k for dx in (-1, 0, 1) for dy in (-1, 0, 1) for k in spot.get((c[0] + dx, c[1] + dy), ()) if np.linalg.norm(pts[k] - p) < SAME]  # fmt: skip
            k = min(near, key=lambda k: np.linalg.norm(pts[k] - p), default=None)
            if k is None:
                k = len(pts)
                pts.append(p)
                spot.setdefault((c[0], c[1]), []).append(k)
            if last is not None and k != last:
                w = float(np.linalg.norm(pts[k] - pts[last]))
                edges[last, k] = w
                edges.setdefault((k, last), w * BACK)
            last = k
        self.pts = np.array(pts) if pts else np.zeros((0, 2))
        for i in range(len(pts)):
            d = np.linalg.norm(self.pts[i + 1 :] - self.pts[i], axis=1)
            for j in np.flatnonzero(d < CUT) + i + 1:
                w = float(d[j - i - 1]) * (1 if d[j - i - 1] < JOIN else CUT_COST)
                for e in ((i, int(j)), (int(j), i)):
                    edges.setdefault(e, w)
        self.nbr = [[] for _ in pts]
        for (i, j), w in edges.items():
            self.nbr[i].append((j, w))
        self.shut = set()  # (from, to) that did not work

    def nearest(self, p):
        """(number, distance) of the trail point next to a place."""
        if not len(self.pts):
            return None, math.inf
        d = np.linalg.norm(self.pts - np.asarray(p, float), axis=1)
        i = int(d.argmin())
        return i, float(d[i])

    def ways(self, s: int) -> tuple:
        """Cost to every point that can be reached, and where one comes from."""
        dist, back, heap = {s: 0.0}, {s: None}, [(0.0, s)]
        while heap:
            d, i = heappop(heap)
            if d > dist[i]:
                continue
            for j, w in self.nbr[i]:
                if (i, j) not in self.shut and d + w < dist.get(j, math.inf):
                    dist[j], back[j] = d + w, i
                    heappush(heap, (d + w, j))
        return dist, back

    def path(self, a: int, b: int) -> list:
        _, back = self.ways(a)
        if b not in back:
            return []
        out = [b]
        while back[out[-1]] is not None:
            out.append(back[out[-1]])
        return out[::-1]


def length(order, d) -> float:
    return sum(d[a][b] for a, b in zip([0, *order], order))


def best_round(d, budget: float, stop: float) -> list:
    """Which places (1..n, 0 is here) and in which order: as many as fit into ``budget``, then the shortest way.
    ``d``: costs, may be infinite and different there and back. Grown by the cheapest insertion, then improved by moving and turning parts."""
    n, seeds, best = len(d) - 1, [], []

    def cost(o):
        return length(o, d) + stop * len(o)

    def better(o):
        c, again = cost(o), True
        while again:
            again = False
            for i in range(len(o)):
                for j in range(i + 1, len(o) + 1):
                    part, rest = o[i:j], o[:i] + o[j:]
                    turned = o[:i] + part[::-1] + o[j:]
                    moved = (
                        [rest[:k] + part + rest[k:] for k in range(len(rest) + 1)]
                        if j - i <= 3
                        else []
                    )
                    for t in [turned, *moved]:
                        if (ct := cost(t)) < c - 1e-6:
                            o, c, again = t, ct, True
                            break
                    if again:
                        break
                if again:
                    break
        return o

    seeds = sorted(
        (k for k in range(1, n + 1) if math.isfinite(d[0][k])), key=lambda k: d[0][k]
    )
    for first in seeds[:4]:
        o = [first] if cost([first]) <= budget else []
        while o:
            tries = [
                (cost(o[:i] + [k] + o[i:]), i, k)
                for k in range(1, n + 1)
                if k not in o
                for i in range(len(o) + 1)
            ]
            c, i, k = min(tries, default=(math.inf, 0, 0))
            if not k or c > budget:
                shorter = better(o)
                if cost(shorter) < cost(o) - 1e-6:
                    o = shorter
                    continue
                break
            o = o[:i] + [k] + o[i:]
        o = better(o)
        if (len(o), -cost(o)) > (len(best), -cost(best) if best else -math.inf):
            best = o
    return best


class Farm:
    NEAR, LATE_S = 5.0, 12.0
    slack = 1.1  # the way back costs more in the plan than on the clock

    def __init__(self, visited, starts=(0,), spots=(), speed: float = SPEED):
        self.ground, self.speed = Ground(visited, starts), speed
        self.spots, self.no_way = [], []
        for s in spots:
            i, away = self.ground.nearest(s["pos"])
            (self.spots if away <= BESIDE else self.no_way).append(
                {**s, "at": i, "tries": 0, "done": False}
            )
        self.stops, self.path, self.goal = [], [], None
        self.end = self.since = 0.0
        self.last, self.again = None, False
        self.got, self.lost = [], []

    def start(self, now: float, pos, minutes: float = 5.0) -> dict:
        self.end = now + 60 * minutes
        r = self._plan(now, pos)
        if r["ok"] and len(self.stops) < LEAST:
            r = {
                "ok": False,
                "why": f"only {len(self.stops)} places can be reached in this time, a round needs {LEAST}",
            }
        if not r["ok"]:
            self.stops, self.goal, self.path = [], None, []
        return r

    def _plan(self, now, pos) -> dict:
        here, away = self.ground.nearest(pos)
        if here is None or away > 2 * BESIDE:
            return {"ok": False, "why": "she is not on ground she knows"}
        left = [s for s in self.spots if not s["done"] and s["tries"] < 2]
        if not left:
            return {"ok": False, "why": "no known place left"}
        dist, _ = self.ground.ways(here)
        left = sorted(
            (s for s in left if s["at"] in dist), key=lambda s: dist[s["at"]]
        )[:MOST]
        if not left:
            return {"ok": False, "why": "no known way to any of them"}
        d = [[dist.get(s["at"], math.inf) / self.speed for s in [{"at": here}, *left]]]
        for s in left:
            w, _ = self.ground.ways(s["at"])
            d.append(
                [w.get(here, math.inf) / self.speed]
                + [w.get(q["at"], math.inf) / self.speed for q in left]
            )
        order = best_round(d, self.slack * (self.end - now), PICK_S)
        self.stops, self.path, self.goal = [left[k - 1] for k in order], [], None
        s = length(order, d) + PICK_S * len(order)
        return {"ok": True, "stops": [[s["item"], *map(float, s["pos"])] for s in self.stops], "items": len(order), "minutes": round(s / 60, 1)}  # fmt: skip

    def _go(self, now, pos) -> bool:
        """The way to the next stop, point by point; False: none left."""
        while self.stops:
            self.goal = self.stops[0]
            here, _ = self.ground.nearest(pos)
            self.path = self.ground.path(here, self.goal["at"])
            if self.path:
                self.since = now
                return True
            self.stops.pop(0)["tries"] += 1
        self.goal = None
        return False

    def next_target(self, now: float, pos):
        """Call it at every think step."""
        pos = np.asarray(pos, float)
        if (
            self.again
        ):  # time won or lost on the way: is there a better rest of the round now?
            self.again = False
            self._plan(now, pos)
        if now > self.end or (self.goal is None and not self._go(now, pos)):
            self.goal, self.stops, self.path = None, [], []
            return None
        while self.path:  # she aims at the second point: having come to that one, the first is behind her too
            k = next(
                (
                    k
                    for k in (2, 1, 0)
                    if k < len(self.path)
                    and np.linalg.norm(self.ground.pts[self.path[k]] - pos) < self.NEAR
                ),
                None,
            )
            if k is None:
                break
            self.last, self.since = self.path[k], now
            del self.path[: k + 1]
        if now - self.since > self.LATE_S:
            self.failed(now, pos)
            return self.next_target(now, pos) if self.goal or self.stops else None
        if self.path:
            return self.ground.pts[self.path[min(1, len(self.path) - 1)]].copy()
        return np.asarray(self.goal["pos"], float)

    @property
    def at_goal(self) -> bool:
        """The trail is walked to its end: look for the thing now."""
        return self.goal is not None and not self.path

    def arrived(self) -> None:
        """It was picked up (or is not there): on to the next one."""
        if self.goal is not None:
            self.goal["done"] = True
            self.got.append(self.goal["item"])
            self.stops, self.goal, self.path, self.again = (
                self.stops[1:],
                None,
                [],
                True,
            )

    def failed(self, now: float, pos) -> None:
        """She does not get on. The piece of trail in front of her is shut in this direction, and the round is planned again."""
        if self.goal is None:
            return
        if self.path:
            j = self.path[0]
            near = np.flatnonzero(
                np.linalg.norm(self.ground.pts - np.asarray(pos, float), axis=1) < 12
            )
            self.ground.shut |= {
                (int(i), j)
                for i in [*near, *([self.last] if self.last is not None else [])]
            }
        else:
            self.goal["tries"] = 2
        self.goal["tries"] += 0.5
        self.lost.append(self.goal["item"])
        if not self._plan(now, pos)["ok"]:
            self.stops, self.path, self.goal = [], [], None


def from_map(state, places, area: str, wants, now: float, blocked=()) -> Farm:
    """``state``: the explorer's saved <map>.json; ``places``: genshin_finder's Places. Only what is surely there now."""
    d = json.loads(Path(state).read_text(encoding="utf-8"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "genshin_finder"))
    import finder

    names = {h[0]["name"] for w in wants if (h := finder.search(w, 1))}
    spots = [{"item": p["item"], "pos": p["pos"]} for p in places.all if p["area"] == area and p["item"] in names and places.there(p, now) is True]  # fmt: skip
    f = Farm(d["visited"], d.get("starts") or [0], spots)
    for b in blocked:
        f.ground.shut |= {(i, int(j)) for j in np.flatnonzero(np.linalg.norm(f.ground.pts - np.asarray(b, float), axis=1) < 9) for i, _ in f.ground.nbr[int(j)]}  # fmt: skip
    return f
