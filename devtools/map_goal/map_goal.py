"""Where should she explore next? Reads the big map with what her own steps taught her. No keys, no clicks (dev only; README.md).

    m = MapGoal(picture)                       # a north-up picture of the big map (map_helper's atlas), as OpenCV gives it
    m.teach(walked, blocked)                   # places on that picture: where she walked, where she could not go on (wall, climb, water)
    g = m.goal(here)                           # {"ok", "why", "goal", "way": [points], "sure", "new", "seconds"}
    m.failed(place)                            # she could not get there: that is a lesson, too

Which colours are mountain or water is not written anywhere: every game draws its own map. Ground that looks like nothing she knows is
"don't know", and a goal is only given when the weakest piece of the way there is likely walkable."""

from __future__ import annotations

import math
from heapq import heappop, heappush

import cv2
import numpy as np

CELL = 8  # map pixels of one square
LEAST = 40, 4  # squares walked and squares blocked before she may read the map at all
SURE = 0.7  # the weakest piece of a way must be this likely
AROUND, NEW = (
    5,
    25,
)  # a goal must have this many unwalked, walkable squares within this many squares
START_S = 70.0  # what beginning a new way costs: far goals must be worth it
NOT_BEFORE_S = 20.0  # nearer than this is no goal
OLD = 1.7  # ground she knows already is this much dearer, so that the way itself shows something new
BEHIND = (
    0.15  # what an unwalked square around the goal counts, against 1 for one on the way
)
ROAD = (
    0.8,
    60,
)  # a long light line is a road on every map we know: this likely, if at least this many pixels long


class MapGoal:
    def __init__(self, picture, speed: float = 2.0, roads: bool = True):
        """``speed``: map pixels a second. ``roads``: believe in roads before she has walked on one."""
        self.speed = speed
        self.high, self.wide = picture.shape[0] // CELL, picture.shape[1] // CELL
        self.f = self._features(picture[: self.high * CELL, : self.wide * CELL])
        self.road = (
            self._roads(picture)[: self.high, : self.wide]
            if roads
            else np.zeros((self.high, self.wide), bool)
        )
        self.walked = np.zeros((self.high, self.wide), bool)
        self.blocked = np.zeros((self.high, self.wide), bool)
        self.shut = np.zeros(
            (self.high, self.wide), bool
        )  # she failed right there, even if she once walked over it
        self.p = None

    @staticmethod
    def _features(pic) -> np.ndarray:
        """For each square: its colour, how lively it is, whether a light line runs through it, and the colour around it."""
        lab = cv2.cvtColor(pic, cv2.COLOR_BGR2LAB).astype(np.float32)
        light = lab[..., 0]
        fine = np.abs(light - cv2.blur(light, (9, 9)))
        line = np.maximum(
            0, light - cv2.medianBlur(light.astype(np.uint8), 21).astype(np.float32)
        )
        h, w = pic.shape[0] // CELL, pic.shape[1] // CELL

        def small(a):
            return cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)

        mean = small(lab)
        wide = cv2.blur(mean, (3, 3))
        f = np.dstack(
            [mean, small(fine), small(line), wide, cv2.blur(small(fine), (3, 3))]
        )
        f = (f - np.median(f, (0, 1))) / (f.std((0, 1)) + 1e-3)
        return f.reshape(h * w, -1).astype(np.float32)

    @staticmethod
    def _roads(pic) -> np.ndarray:
        light = cv2.cvtColor(pic, cv2.COLOR_BGR2GRAY)
        line = ((light.astype(int) - cv2.medianBlur(light, 21) > 22) * 255).astype(
            np.uint8
        )
        n, lab, stat, _ = cv2.connectedComponentsWithStats(line)
        long = (np.maximum(stat[:, 2], stat[:, 3]) >= ROAD[1]) & (
            stat[:, 4] < 0.25 * stat[:, 2] * stat[:, 3] + 12 * ROAD[1]
        )
        long[0] = False
        return (
            cv2.resize(
                long[lab].astype(np.float32),
                (pic.shape[1] // CELL, pic.shape[0] // CELL),
                interpolation=cv2.INTER_AREA,
            )
            > 0.12
        )

    def _cell(self, p):
        i, j = int(p[1] // CELL), int(p[0] // CELL)
        return (i, j) if 0 <= i < self.high and 0 <= j < self.wide else None

    def teach(self, walked=(), blocked=()) -> None:
        for places, grid in ((walked, self.walked), (blocked, self.blocked)):
            for p in places:
                if (c := self._cell(p)) is not None:
                    grid[c] = True
        self.p = None

    def failed(self, place) -> None:
        """What stopped her is seldom one square: the ones around it count as well, unless she has walked there.
        The square itself is shut in any case (2026-12-28: she ran 46 times at a spot she had once walked over)."""
        if (c := self._cell(place)) is not None:
            self.shut[c] = True
        self.teach(
            blocked=[
                (place[0] + a, place[1] + b)
                for a in (-CELL, 0, CELL)
                for b in (-CELL, 0, CELL)
            ]
        )

    def read(self) -> np.ndarray | None:
        """How likely each square can be walked, from the most alike squares she knows; 0.5: like nothing she knows."""
        if self.p is not None:
            return self.p
        yes, no = self.walked & ~self.blocked, self.blocked & ~self.walked
        if yes.sum() < LEAST[0] or no.sum() < LEAST[1]:
            return None

        def near(mask, k):
            some = self.f[mask.ravel()]
            if len(some) > 600:
                some = some[
                    np.random.default_rng(0).choice(len(some), 600, replace=False)
                ]
            k = min(k, len(some))
            d = (
                (self.f**2).sum(1)[:, None]
                + (some**2).sum(1)[None]
                - 2 * self.f @ some.T
            )
            return np.sqrt(np.maximum(np.partition(d, k - 1, axis=1)[:, :k].mean(1), 0))

        a, b = near(yes, 5), near(no, 3)
        own = (
            np.sqrt(self.f.shape[1]) * 0.35
        )  # as unlike as two squares of the same kind may be
        x = (b - a) / (a + b + 1e-6) * 4
        trust = np.clip(1.6 - np.minimum(a, b) / own / 2, 0, 1)
        p = 0.5 + trust * (1 / (1 + np.exp(-x)) - 0.5)
        p = (
            cv2.blur(p.reshape(self.high, self.wide).astype(np.float32), (3, 3)) * 0.4
            + p.reshape(self.high, self.wide) * 0.6
        )
        p[self.road] = np.maximum(p[self.road], ROAD[0])
        p[self.walked] = 0.98
        p[self.blocked & ~self.walked] = 0.03
        p[self.shut] = 0.03
        self.p = p
        return p

    def goal(self, here, sure: float = SURE, most_s: float = 240.0) -> dict:
        p, at = self.read(), self._cell(here)
        if at is None:
            return {"ok": False, "why": "she is outside this picture"}
        if p is None:
            return {
                "ok": False,
                "why": "too few steps and walls known to read this map",
            }
        cost, back, path_new = self._ways(at, p, sure, most_s)
        fresh = (~self.walked & (p >= sure)).astype(np.float32)
        new = cv2.boxFilter(
            fresh,
            -1,
            (2 * AROUND + 1,) * 2,
            normalize=False,
            borderType=cv2.BORDER_CONSTANT,
        )
        score = np.where(
            np.isfinite(cost) & ~self.walked,
            (path_new + BEHIND * new) / (cost + START_S),
            0,
        )
        score[(new < NEW) | (cost < NOT_BEFORE_S)] = 0
        g = np.unravel_index(int(score.argmax()), score.shape)
        if score[g] <= 0:
            return {"ok": False, "why": "no new ground that is likely reachable"}
        way, c = [], g
        while c is not None:
            way.append(c)
            c = back.get(c)
        way = way[::-1]
        px = [[(j + 0.5) * CELL, (i + 0.5) * CELL] for i, j in way]
        return {"ok": True, "goal": px[-1], "way": px[1:] or px, "sure": round(float(min(p[c] for c in way[1:] or way)), 2),
                "new": int(path_new[g]), "around": int(new[g]), "seconds": round(float(cost[g]))}  # fmt: skip

    def _ways(self, at, p, sure, most_s):
        """Seconds to every square over likely ground; unsure ground is dearer, so known ground and roads are taken first."""
        cost, back, heap = np.full(p.shape, np.inf), {at: None}, [(0.0, at)]
        real, new = np.full(p.shape, np.inf), np.zeros(p.shape)
        cost[at] = real[at] = 0
        step = CELL / self.speed
        while heap:
            d, (i, j) = heappop(heap)
            if d > cost[i, j]:
                continue
            for a, b in (
                (-1, 0),
                (1, 0),
                (0, -1),
                (0, 1),
                (-1, -1),
                (-1, 1),
                (1, -1),
                (1, 1),
            ):
                y, x = i + a, j + b
                if not (0 <= y < self.high and 0 <= x < self.wide) or p[y, x] < sure:
                    continue
                if a and b and min(p[i, x], p[y, j]) < sure:  # not between two rocks
                    continue
                t = step * math.hypot(a, b)
                c = d + t * (1 + 3 * (1 - p[y, x])) * (OLD if self.walked[y, x] else 1)
                if c < cost[y, x] and real[i, j] + t <= most_s:
                    cost[y, x], real[y, x], new[y, x] = (
                        c,
                        real[i, j] + t,
                        new[i, j] + (not self.walked[y, x]),
                    )
                    back[y, x] = (i, j)
                    heappush(heap, (c, (y, x)))
        return real, back, new


def from_saved(picture, state: dict, to_picture, **kw) -> MapGoal:
    """``state``: the explorer's saved <map>.json (visited, walls); ``to_picture(place) -> place`` turns its places into places of the
    picture (map_helper.there with a good fit). A wall lies a little ahead of where she stood, in the direction noted (0 is up)."""
    m = MapGoal(picture, **kw)
    walls = []
    for p, way in state.get("walls", []):
        a = math.radians(float(way))
        walls.append(to_picture((p[0] + 8 * math.sin(a), p[1] - 8 * math.cos(a))))
    m.teach([to_picture(p) for p in state["visited"]], walls)
    return m
