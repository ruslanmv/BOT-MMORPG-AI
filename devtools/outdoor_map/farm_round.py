"""Farming in the walking explorer: a round over known ground to the things she met before, then on with exploring. Sends nothing itself.

    r = Round(finds, places, area, wants)      # wants: ["Cor Lapis"], or nothing: whatever is there to pick up
    r.on(now, pos, trail, starts, free, left)  # each think step: is there a round? free: nobody near, not hurt, on no other errand
    r.target(now, pos)                         # where to walk now, or None
    r.took(now, pos)                           # F was pressed here

The plan is devtools/farming/farming.py. Without wishes the finds need no names; with wishes only named places count
(genshin_finder/names.py fill). A thing already taken counts again only when its return time is known and over."""

from __future__ import annotations

import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "farming"), str(HERE.parent / "genshin_finder")]
import farming  # noqa: E402

REACH, LOOK_S, AGAIN_S, MOST_MIN = 4.0, 4.0, 60.0, 10.0
CAREFUL_S = 8.0  # after a bump: from trail point to trail point, no corner is cut


def way_to(p, q) -> float:
    return math.degrees(math.atan2(q[0] - p[0], p[1] - q[1])) % 360


def places():
    """The named places of this PC, or None: then only finds without names."""
    try:
        import finder

        return finder.Places()
    except (OSError, ValueError):
        return None


class Round:
    def __init__(
        self, finds, places=None, area="", wants=(), walls=None, wall=time.time
    ):
        self.finds, self.places, self.area, self.wall = finds, places, area, wall
        self.walls = walls  # known walls and places where she fell: the round goes round them, it never overrules them
        self.wants, self.farm, self.asked, self.here = list(wants), None, -1e9, None
        self.bump_at = -1e9
        self.gone = []  # not there when she came: not again in this run
        self.count = {"rounds": 0, "planned": 0, "taken": 0, "not_there": 0, "not_reached": 0, "why_not": ""}  # fmt: skip

    def spots(self) -> list:
        out = []
        if not self.wants:
            out = [{"item": f["kind"], "pos": f["pos"]} for f in self.finds.all if f["pressed"] is None]  # fmt: skip
        if self.places is not None and self.places.all:
            try:
                out += self._named(self.wall())
            except OSError as e:  # the list of items is made on each PC once
                self.count["why_not"] = str(e)[:160]
        return [s for s in out if all(math.dist(s["pos"], g) > REACH for g in self.gone)]  # fmt: skip

    def _named(self, now) -> list:
        import finder

        names = {h[0]["name"] for w in self.wants if (h := finder.search(w, 1))}
        out = []
        for p in self.places.all:
            # without wishes the finds are there already; from here come those that have grown back
            fits = p["item"] in names if self.wants else p["taken"] is not None
            if p["area"] == self.area and fits and self.places.there(p, now) is True:
                out.append({"item": p["item"], "pos": p["pos"]})
        return out

    @property
    def active(self) -> bool:
        return self.farm is not None

    def on(self, now, pos, trail, starts, free, left_s) -> bool:
        if self.farm is not None and not free:
            self.farm.since, self.here = now, None  # held up by something more important  # fmt: skip
            return False
        if self.farm is None and free and now - self.asked >= AGAIN_S:
            self.asked, spots = now, self.spots()
            if len(spots) < farming.LEAST:
                self.count["why_not"] = self.count["why_not"] if "item list" in self.count["why_not"] else f"only {len(spots)} things known, a round needs {farming.LEAST}"  # fmt: skip
                return False
            farm = farming.Farm(trail, starts or [0], spots)
            self._shut(farm.ground)
            r = farm.start(now, pos, min(MOST_MIN, left_s / 60))
            if not r["ok"]:
                self.count["why_not"] = r["why"]
                return False
            self.farm, self.here = farm, None
            self.count["rounds"] += 1
            self.count["planned"] += r["items"]
        return self.farm is not None

    def _shut(self, ground) -> None:
        """Pieces of trail the walker would refuse are planned around from the start. Where she walked herself a wall beside the
        trail does not count, only a danger (a fall, an enemy); a short cut nobody walked must be free of both."""
        if self.walls is None or not self.walls.walls:
            return
        for i, p in enumerate(ground.pts):
            if not self.walls.near(p):
                continue
            for j, cost in ground.nbr[i]:
                q = ground.pts[j]
                walked = cost <= 1.01 * farming.BACK * math.dist(p, q)  # there or back
                if (self.walls.danger if walked else self.walls.blocked)(p, way_to(p, q)):  # fmt: skip
                    ground.shut.add((i, j))

    def close(self, pos) -> bool:
        """The thing is a few steps away: small steps, no turning of the camera (a turn is walked for 3 s, and she would circle)."""
        g = self.farm and self.farm.goal
        return bool(g) and self.farm.at_goal and math.dist(pos, g["pos"]) < 9

    def target(self, now, pos):
        f = self.farm
        if f is None:
            return None
        lost = len(f.lost)
        p = f.next_target(now, pos)
        self.count["not_reached"] += len(f.lost) - lost
        if p is not None and f.at_goal and math.dist(pos, f.goal["pos"]) < REACH:
            self.here = now if self.here is None else self.here
            if now - self.here > LOOK_S:  # no panel came up: it is gone
                self.gone.append(f.goal["pos"])
                self.count["not_there"] += 1
                self.here = None
                f.arrived()
                p = f.next_target(now, pos)
        else:
            self.here = None
            if p is not None and self.close(pos) and self.walls and self.walls.danger(pos, way_to(pos, p)):  # fmt: skip
                f.failed(now, pos)  # from this side it is not safe
                self.count["not_reached"] += 1
                p = f.next_target(now, pos)
        if p is not None and f.path and now - self.bump_at < CAREFUL_S:
            p = f.ground.pts[f.path[0]].copy()
        if p is None:
            self.farm, self.asked = None, now
        return p

    def took(self, now, pos) -> None:
        """Whatever lay here is taken; a thing further along the round may be the one."""
        f = self.farm
        if f is None:
            return
        for s in f.stops:
            if math.dist(s["pos"], pos) < 10:
                self.count["taken"] += 1
                self.here = None
                if s is f.goal:
                    f.arrived()
                else:
                    s["done"], f.again = True, True
                return
