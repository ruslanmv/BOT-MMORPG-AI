"""Where enemies live: a memory of camps, and which place to go to next. Offline: it reads and writes one private file, nothing else.

    m = Camps(".dev-data/game_sessions/memory/camps.json")
    c = m.add("springvale-upper-1", "Springvale", "upper", area=3, pos=(12, -40), sigma=4)
    m.saw(c, now, levels=[31, 31], count=1)        # two looks that say the same
    m.cleared(c, now)                              # the fight was won and nothing is left
    m.empty(c, now)                                # she was there and saw nobody
    m.visit(c, now, minutes=4, travel_s=50, encounters=3, health_lost=0.1, back=True)
    m.next(now)                                    # {"camp", "why", "ranking", "not_now", "look_again_at"}

    python camps.py FILE status | next | replay EVENTS.jsonl [--max-level 35]

**A timer is no evidence.** After a clear or an empty look a time is set when it is worth LOOKING again. Only two looks that agree make a camp
available. The states: UNKNOWN (never seen), AVAILABLE (seen lately), CLEARED (beaten or empty, not time to look yet), WAITING_FOR_REVIEW (time to
look again), UNREACHABLE (three ways in vain), DANGEROUS (too strong, or it cost too much; only a person takes that back: ``trust``).

Safety and reachability come before every score: a camp counts only with a quiet name (genshin_finder/places.py), a waypoint where an arrival was
seen, a known way there and a way back that was really walked. The explorer does not use this file yet.
"""

from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "genshin_finder"))
import places  # noqa: E402

UNKNOWN, AVAILABLE, CLEARED = "UNKNOWN", "AVAILABLE", "CLEARED"
WAITING, UNREACHABLE, DANGEROUS = "WAITING_FOR_REVIEW", "UNREACHABLE", "DANGEROUS"

VERSION = 1
HOUR = 3600.0
FRESH_S = 0.5 * HOUR  # a sighting older than this is worth a look, not a promise
FIRST_REVIEW_S = 6 * HOUR  # a guess when looking again is worth it, no claim about the game
MOST_REVIEW_S = 48 * HOUR
IN_VAIN = 3  # ways in a row that did not arrive
TOO_DEAR = 0.4  # share of her health lost in one visit
KEEP = 50  # visits remembered per camp

# The owner's order (2026-12-28). Names only: whether one lands safely there and who lives there must still be seen.
CANDIDATES = (("Dawn Winery", "statue"), ("Starfell Lake", "statue"), ("Springvale", "upper"), ("Whispering Woods", "road"), ("Windrise", "statue"))  # fmt: skip


@dataclass
class Camp:
    id: str
    region: str
    pin: str = ""  # which waypoint of that region (Springvale has an upper and a lower one)
    area: int | None = None  # the explorer's area number: positions of two areas do not compare
    pos: list | None = None  # small-map pixels in that area
    sigma: float = 10.0  # how unsure the position is
    waypoint_ok: bool = False  # an arrival there was seen
    route: list = field(default_factory=list)  # points from the waypoint to the camp
    way_back_ok: bool = False  # the way back was walked once
    kind: str = ""
    levels: list = field(default_factory=list)  # of the last confirmed sighting
    count: int | None = None
    last_seen: float | None = None
    last_clear: float | None = None
    last_empty: float | None = None
    next_review: float | None = None
    wait_s: float = FIRST_REVIEW_S
    in_vain: int = 0  # in a row
    danger: str = ""
    looks_again: int = 0  # reviews after the time was up
    found_again: int = 0  # ... and somebody was there
    visits: list = field(default_factory=list)

    def state(self, now: float) -> str:
        if self.danger:
            return DANGEROUS
        if self.in_vain >= IN_VAIN:
            return UNREACHABLE
        gone = max((t for t in (self.last_clear, self.last_empty) if t is not None), default=None)  # fmt: skip
        if self.last_seen is None and gone is None:
            return UNKNOWN
        if self.last_seen is not None and (gone is None or self.last_seen > gone):
            return AVAILABLE if now - self.last_seen <= FRESH_S else WAITING
        return WAITING if self.next_review is None or now >= self.next_review else CLEARED  # fmt: skip


def _agree(levels) -> bool:
    return len(levels) >= 2 and levels[-1] == levels[-2]


class Camps:
    def __init__(self, path=None, max_level: int = 35):
        self.path, self.max_level, self.camps = path and Path(path), max_level, {}
        if self.path and self.path.exists():
            d = json.loads(self.path.read_text(encoding="utf-8"))  # broken: say so, never start empty over it
            if d.get("version") != VERSION:
                raise ValueError(f"{self.path.name}: version {d.get('version')}, this program knows {VERSION}")  # fmt: skip
            self.camps = {c["id"]: Camp(**c) for c in d["camps"]}

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps({"version": VERSION, "camps": [asdict(c) for c in self.camps.values()]}, indent=0), encoding="utf-8")  # fmt: skip
        os.replace(new, self.path)  # a crash leaves the old file whole

    # --- which camp is it

    def find(self, region, pin, area, pos, sigma=10.0):
        """The camp at this place, or None: nobody near, or two that could both be meant. Two pins of one region stay two."""
        near = []
        for c in self.camps.values():
            if (c.region, c.pin, c.area) != (region, pin, area) or c.pos is None:
                continue
            d = math.dist(c.pos, pos) / math.hypot(c.sigma, sigma)
            if d <= 2.5:
                near.append((d, c.id))
        near.sort()
        if not near or (len(near) > 1 and near[1][0] < 2 * near[0][0] + 0.5):
            return None
        return self.camps[near[0][1]]

    def add(self, id, region, pin="", area=None, pos=None, sigma=10.0, **more) -> Camp:
        """A new camp, or the one with this name: its place becomes the mean of both, the surer one counts more."""
        c = self.camps.get(id)
        if c is None:
            c = self.camps[id] = Camp(id, region, pin, area, None if pos is None else [float(v) for v in pos], float(sigma), **more)  # fmt: skip
            return c
        if (c.region, c.pin) != (region, pin):
            raise ValueError(f"{id} is at {c.region} {c.pin}, not at {region} {pin}")
        if pos is not None and c.pos is not None and c.area == area:
            a, b = 1 / c.sigma**2, 1 / float(sigma) ** 2
            c.pos = [(a * p + b * q) / (a + b) for p, q in zip(c.pos, map(float, pos))]
            c.sigma = max(2.0, (a + b) ** -0.5)  # never surer than the map itself
        elif pos is not None:
            c.area, c.pos, c.sigma = area, [float(v) for v in pos], float(sigma)
        return c

    # --- what was seen

    def _reviewed(self, c, now, somebody: bool) -> None:
        if c.next_review is not None and now >= c.next_review:
            c.looks_again += 1
            c.found_again += somebody

    def saw(self, c, now, levels=(), count=None, kind="") -> bool:
        """Enemies there. Counts only when the last two readings agree. Too strong: dangerous, whatever the readings before said."""
        levels = [v for v in levels if v is not None]
        if any(a == b > self.max_level for a, b in zip(levels, levels[1:])):
            c.danger = f"level {max(levels)} seen, {self.max_level} is the most"
        if not _agree(levels):
            return False
        self._reviewed(c, now, True)
        c.levels, c.last_seen = [int(v) for v in levels[-2:]], now
        c.count, c.kind = count if count is not None else c.count, kind or c.kind
        c.next_review, c.wait_s = None, FIRST_REVIEW_S
        return True

    def cleared(self, c, now) -> None:
        c.last_clear, c.wait_s = now, FIRST_REVIEW_S
        c.next_review = now + c.wait_s

    def empty(self, c, now) -> None:
        """Nobody there. Each empty look in a row makes the next one later; it never says when they come back."""
        self._reviewed(c, now, False)
        if c.last_empty is not None and c.last_empty >= max(c.last_seen or 0, c.last_clear or 0):  # fmt: skip
            c.wait_s = min(2 * c.wait_s, MOST_REVIEW_S)
        c.last_empty = now
        c.next_review = now + c.wait_s

    def visit(self, c, now, minutes, travel_s, encounters=0, health_lost=0.0, climbs=0, falls=0, helped=0, back=False, fell=False) -> None:  # fmt: skip
        """She arrived and left again. ``fell``: a character fell in the fight. ``helped``: a person had to step in."""
        c.waypoint_ok, c.in_vain = True, 0
        c.way_back_ok = c.way_back_ok or bool(back)
        c.visits = (c.visits + [{"at": now, "minutes": float(minutes), "travel_s": float(travel_s), "encounters": int(encounters), "health_lost": float(health_lost), "climbs": int(climbs), "falls": int(falls), "helped": int(helped), "back": bool(back)}])[-KEEP:]  # fmt: skip
        if fell:
            c.danger = "a character fell here"
        elif health_lost >= TOO_DEAR:
            c.danger = f"{health_lost:.0%} of her health lost in one visit"

    def not_reached(self, c, now) -> None:
        c.in_vain += 1

    def trust(self, id, who: str) -> None:
        """A person looked at it: not dangerous, or reachable again."""
        if not who:
            raise ValueError("say who looked at it")
        self.camps[id].danger, self.camps[id].in_vain = "", 0

    # --- where to go

    def why_not(self, c, now) -> str:
        """The first reason against this camp; empty when she may go there. Safety, then the way, then whether it makes sense."""
        if not places.safe_place(f"{c.region}, Mondstadt"):
            return "not on the quiet list"
        s = c.state(now)
        if s == DANGEROUS:
            return f"dangerous: {c.danger}"
        if s == UNREACHABLE:
            return f"not reached {c.in_vain} times in a row"
        if not c.waypoint_ok:
            return "nobody has seen an arrival there yet"
        if not c.route:
            return "no known way from the waypoint"
        if not c.way_back_ok:
            return "the way back was never walked"
        if s == UNKNOWN:
            return "nobody was ever seen there"
        if s == CLEARED:
            return "empty or beaten, not time to look again yet"
        return ""

    def score(self, c, now, stay_min=5.0) -> float:
        """Enemies to expect in five minutes, the way there included, less for everything that went wrong there before. Few visits count
        little: every number starts from a careful guess (one enemy in five minutes)."""
        v = c.visits
        n, minutes = len(v), sum(x["minutes"] for x in v)
        rate = 5 * (sum(x["encounters"] for x in v) + 1) / (minutes + 5)
        there = 1.0 if c.state(now) == AVAILABLE else (c.found_again + 1) / (c.looks_again + 2)  # fmt: skip
        travel = sum(x["travel_s"] for x in v) / n / 60 if n else 2.0
        back = (sum(x["back"] for x in v) + 1) / (n + 1)
        way = 1 / (1 + 0.5 * c.in_vain)
        m = max(n, 1)
        trouble = 2 * sum(x["health_lost"] for x in v) / m + sum(x["falls"] for x in v) / m + sum(x["helped"] for x in v) / m + 0.1 * sum(x["climbs"] for x in v) / m  # fmt: skip
        return rate * there * stay_min / (stay_min + travel) * back * way / (1 + trouble)

    def next(self, now) -> dict:
        """The best camp she may go to, or None and the reason for each one."""
        no, ranking = {}, []
        names = [n for n, _ in CANDIDATES]
        for c in self.camps.values():
            if why := self.why_not(c, now):
                no[c.id] = why
            else:
                ranking.append((round(self.score(c, now), 3), c.id))
        turn = {c.id: names.index(c.region) if c.region in names else len(names) for c in self.camps.values()}  # fmt: skip
        ranking.sort(key=lambda r: (-r[0], turn[r[1]], r[1]))
        later = [c.next_review for c in self.camps.values() if c.state(now) == CLEARED and c.next_review]  # fmt: skip
        best = ranking[0][1] if ranking else None
        why = "" if best else "no place she may go to: " + ("; ".join(f"{k}: {v}" for k, v in no.items()) or "no camp is known yet")  # fmt: skip
        return {"camp": best, "why": why, "ranking": ranking, "not_now": no, "look_again_at": None if best or not later else min(later)}  # fmt: skip

    def to_check(self) -> list:
        """The owner's places that still need a person: no arrival seen, no way back, or nobody ever seen there."""
        out = []
        for name, pin in CANDIDATES:
            here = [c for c in self.camps.values() if c.region == name and (c.pin == pin or not c.pin)]  # fmt: skip
            if not any(c.waypoint_ok and c.route and c.way_back_ok and c.last_seen for c in here):  # fmt: skip
                out.append(f"{name} ({pin})")
        return out


DO = {"saw", "cleared", "empty", "visit", "not_reached"}


def replay(m: Camps, rows) -> int:
    """Saved events in the order of their time: {"at", "do": "add"|"saw"|..., "camp", ...}. All or nothing: a wrong row changes nothing."""
    trial = Camps(max_level=m.max_level)
    trial.camps = {k: Camp(**json.loads(json.dumps(asdict(c)))) for k, c in m.camps.items()}  # fmt: skip
    last, n = -math.inf, 0
    for n, row in enumerate(rows, 1):
        r = dict(row)
        at, do, id = r.pop("at"), r.pop("do"), r.pop("camp")
        if at < last:
            raise ValueError(f"row {n}: older than the row before")
        last = at
        if do == "add":
            trial.add(id, **r)
        elif do in DO and id in trial.camps:
            getattr(trial, do)(trial.camps[id], at, **r)
        else:
            raise ValueError(f"row {n}: unknown {'camp ' + str(id) if do in DO else 'event ' + str(do)}")  # fmt: skip
    m.camps = trial.camps
    return n


def main(argv=None) -> int:
    import argparse
    import time

    p = argparse.ArgumentParser(description="The memory of enemy camps. Offline: reads and writes this one file only.")  # fmt: skip
    p.add_argument("file")
    p.add_argument("what", choices=("status", "next", "replay"))
    p.add_argument("events", nargs="?")
    p.add_argument("--max-level", type=int, default=35)
    p.add_argument("--now", type=float, default=None)
    a = p.parse_args(argv)
    now = time.time() if a.now is None else a.now
    m = Camps(a.file, a.max_level)
    if a.what == "replay":
        if not a.events:
            p.error("replay needs a file with events")
        lines = Path(a.events).read_text(encoding="utf-8").splitlines()
        n = replay(m, [json.loads(x) for x in lines if x.strip()])
        m.save()
        print(json.dumps({"events": n, "camps": len(m.camps)}))
    elif a.what == "next":
        r = m.next(now)
        print(json.dumps(r | {"a_person_must_check": m.to_check()}))
        return 0 if r["camp"] else 1
    else:
        for c in m.camps.values():
            print(json.dumps({"camp": c.id, "state": c.state(now), "why_not": m.why_not(c, now), "visits": len(c.visits)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
