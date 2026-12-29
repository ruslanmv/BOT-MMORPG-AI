"""A pretend hour with enemies that follow her: when to run, when to teleport, when to go to the statue, and how much room to leave. Dev only, no game.

    python devtools/chase/chase.py try 1 13                 # practice worlds: every rule by itself
    python devtools/chase/chase.py test 501 541 OUT.json    # today against the chosen rules, once

The land (water, rocks) is outdoor_map/pretend.py, and the escape is the explorer's own ``survival/leave.py``, not a copy. Invented are the enemies, how
she picks her way and what a teleport costs. Units: map pixels and seconds; she runs 2 pixels a second. What it can say: which rule is better, not how
many characters really fall. Harsh: a land as busy as Stormterror's Lair, noticed from farther away, bars seen only just before that, hits 1.4 times as hard, the map opens slowly.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survival"), str(HERE.parent / "outdoor_map")]
import leave  # noqa: E402
import pretend  # noqa: E402

RUN, SPRINT, DT, CELL = 2.0, 3.0, 0.1, 8
LOOK_S = 0.4
VIEW = 40.0  # degrees to each side
SEE_PX, SEEN = 15.0, 0.7  # a bar shows this near, and is found in 7 of 10 looks
GHOST = 0.005  # looks with a bar that is not there
# speed, reach, seconds between two attacks, hits when she stands, hits when she runs
KINDS = {"slow": (1.2, 1.5, 2.2, 0.85, 0.5), "fast": (2.0, 1.5, 2.2, 0.85, 0.5), "shooter": (1.2, 12.0, 3.2, 0.8, 0.35)}  # fmt: skip
CAMPS = (("slow",), ("fast",), ("shooter",), ("slow", "fast"))
WAYS = tuple(range(0, 360, 45))
TODAY = {"hurry": 12.0, "low": 0.0, "statue": 0.0, "berth": 0}


class Low(Exception):
    """Health under ``low`` while running: no more running, teleport."""


class Hour:
    def __init__(self, seed: int, rule: dict, harsh: bool = False):
        camps = 400 if harsh else 150
        self.land, self.rule, self.r = pretend.World(seed), {**TODAY, **rule}, random.Random(seed)  # fmt: skip
        self.wet = self.land.water
        self.solid = np.zeros_like(self.wet)
        yy, xx = np.mgrid[: self.wet.shape[0], : self.wet.shape[1]]
        for (x, y), s in self.land.rocks:
            self.solid[(xx - x) ** 2 + (yy - y) ** 2 < s * s] = 1
        self.shut = (self.wet | self.solid).tolist()
        self.size = len(self.shut)
        self.notice, self.pain, self.open_s, self.see = (10.0, 1.4, 4.0, 11.0) if harsh else (8.0, 1.0, 1.5, SEE_PX)  # fmt: skip
        self.t, self.hp, self.pos, self.cam, self.way = 0.0, 1.0, self.land.pos.tolist(), 0.0, None  # fmt: skip
        self.visited, self.cells, self.bad = [np.array(self.pos)], set(), []
        self.foes = []
        while len(self.foes) < camps:
            p = self.spot()
            if math.dist(p, self.pos) < 30:
                continue
            for k in CAMPS[self.r.randrange(4)]:
                self.foes.append({"kind": k, "home": p, "pos": list(p), "leash": self.r.choice((25, 40, 80)), "on": False, "next": 0.0, "rest": 0.0})  # fmt: skip
        self.fallen, self.count, self.last_heal, self.sprint, self.hurt_at = 0, {"hits": 0, "met": 0, "away": 0, "teleports": 0, "statues": 0, "heals": 0}, -99.0, False, -99.0  # fmt: skip
        self.fell = False

    def ok(self, x, y) -> bool:
        return 120 < x < self.size - 120 and 120 < y < self.size - 120 and not self.shut[int(y)][int(x)]  # fmt: skip

    def spot(self):
        while True:
            p = (self.r.uniform(130, self.size - 130), self.r.uniform(130, self.size - 130))  # fmt: skip
            if self.ok(*p):
                return p

    def go(self, seconds: float, safe: bool = False) -> None:
        """Time goes on: she walks her way, they come and hit."""
        for _ in range(max(1, round(seconds / DT))):
            self.t += DT
            if self.way is not None:
                a, v = math.radians(self.way), (SPRINT if self.sprint else RUN) * DT
                x, y = self.pos[0] + math.sin(a) * v, self.pos[1] - math.cos(a) * v
                if self.ok(x, y):
                    self.pos = [x, y]
                    self.cells.add((int(x) // CELL, int(y) // CELL))
            if safe:
                continue
            for f in self.foes:
                dx, dy = self.pos[0] - f["pos"][0], self.pos[1] - f["pos"][1]
                if not f["on"] and (abs(dx) > self.notice or abs(dy) > self.notice):
                    continue
                d = math.hypot(dx, dy)
                speed, reach, every, still, moving = KINDS[f["kind"]]
                if not f["on"]:
                    if d < self.notice and self.t > f["rest"]:
                        f["on"], f["next"] = True, self.t + self.r.uniform(0.5, 1.5)
                        self.count["met"] += 1
                    continue
                if math.dist(f["pos"], f["home"]) > f["leash"] or d > 25:
                    f["on"], f["pos"], f["rest"] = False, list(f["home"]), self.t + 20
                    continue
                if d > reach:
                    f["pos"][0] += dx / d * speed * DT
                    f["pos"][1] += dy / d * speed * DT
                elif self.t >= f["next"]:
                    f["next"] = self.t + every * self.r.uniform(0.7, 1.4)
                    if self.r.random() < (still if self.way is None else moving):
                        self.count["hits"] += 1
                        self.hurt_at = self.t
                        self.hp -= self.r.uniform(0.05, 0.15) * self.pain
                        if self.hp <= 0:  # the next one comes in
                            self.fallen, self.hp, self.fell = self.fallen + 1, 1.0, True

    def bars(self) -> list:
        """Compass ways of the bars found in one look."""
        out = []
        for f in self.foes:
            dx, dy = f["pos"][0] - self.pos[0], f["pos"][1] - self.pos[1]
            if (
                abs(dx) < self.see
                and abs(dy) < self.see
                and math.hypot(dx, dy) < self.see
            ):
                w = math.degrees(math.atan2(dx, -dy)) % 360
                if leave.apart(w, self.cam) < VIEW and self.r.random() < SEEN:
                    out.append(w)
        if self.r.random() < GHOST:
            out.append((self.cam + self.r.uniform(-VIEW, VIEW)) % 360)
        return out

    def free(self, way, far=6) -> bool:
        a = math.radians(way)
        return all(self.ok(self.pos[0] + math.sin(a) * k, self.pos[1] - math.cos(a) * k) for k in range(1, far))  # fmt: skip

    def escape(self) -> bool:
        """The explorer's own way of leaving. True: away."""
        cap = self.rule["low"]

        def look():
            if self.fell:
                raise Low
            if self.hp < cap:
                raise Low
            return {"health": round(self.hp, 3), "walking": True, "bars": self.bars(), "pos": tuple(self.pos)}  # fmt: skip

        def go(way):
            self.way = way
            self.sprint = way is not None and (self.t - t0) % (leave.SPRINT_S + leave.REST_S) < leave.SPRINT_S  # fmt: skip
            self.go(0.1)
            return {"ok": True}

        t0 = self.t
        try:
            r = leave.leave(look, go, lambda: self.go(1.0), lambda: self.t, self.go, tuple(self.pos), self.visited[-200:],
                            lambda blocked: [w for w in WAYS if self.free(w) and w not in blocked], hurry=self.rule["hurry"])  # fmt: skip
            return r["away"]
        except Low:
            return False
        finally:
            self.way, self.sprint = None, False

    def jump(self) -> bool:
        """Open the map (still being hit), then the loading screen (safe). One in ten finds no pin."""
        self.way = None
        self.go(self.open_s)
        if self.r.random() < 0.1:
            self.go(3.0)
            return False
        self.count["teleports"] += 1
        self.go(10.0, safe=True)
        for f in self.foes:
            f["on"], f["pos"] = False, list(f["home"])
        while True:
            p = self.spot()
            if min(math.dist(p, f["home"]) for f in self.foes) > 14:
                break
        self.pos, self.bad = list(p), []
        self.visited.append(np.array(p))
        return True

    def statue(self) -> None:
        """Teleport to the statue, all well again, teleport back to a new place."""
        while not self.jump():
            pass
        self.go(15.0, safe=True)
        self.count["statues"] += 1
        self.hp, self.fell = 1.0, False
        self.jump()

    def hit(self) -> None:
        self.go(0.5)
        if self.escape():
            self.count["away"] += 1
        else:
            for _ in range(5):
                if self.jump() or self.escape():
                    break
        if self.fell or self.hp < max(0.3, self.rule["statue"]):
            self.statue()

    def choose(self) -> None:
        """Towards what she has not seen, away from water, rocks and remembered bars; turning costs a little."""
        best, way = -1e9, None
        for w in WAYS:
            if not self.free(w):
                continue
            a = math.radians(w)
            new = sum((int(self.pos[0] + math.sin(a + s) * k) // CELL, int(self.pos[1] - math.cos(a + s) * k) // CELL) not in self.cells
                      for k in (8, 16, 24, 32) for s in (-0.3, 0, 0.3))  # fmt: skip
            v = new - (0.02 * leave.apart(w, self.way) if self.way is not None else 0) + self.r.uniform(0, 1.5)  # fmt: skip
            for x, y, till in self.bad:
                if self.t < till:
                    x2, y2 = self.pos[0] + math.sin(a) * 6, self.pos[1] - math.cos(a) * 6  # fmt: skip
                    d2, d1 = math.hypot(x2 - x, y2 - y), math.dist(self.pos, (x, y))
                    if d2 < 16 and d2 < d1:
                        v -= 20
            if v > best:
                best, way = v, w
        self.way = way if way is not None else self.r.choice(WAYS)
        self.cam = self.way

    def play(self, hours: float = 1.0) -> dict:
        row, chosen, before = 0, -9.0, self.hp
        while self.t < hours * 3600:
            seen = self.bars()
            row = row + 1 if seen else 0
            if self.rule["berth"] and row >= self.rule["berth"]:
                for w in seen:  # how far is not known: 10 pixels
                    a = math.radians(w)
                    self.bad.append((self.pos[0] + math.sin(a) * 10, self.pos[1] - math.cos(a) * 10, self.t + 60))  # fmt: skip
                self.bad, chosen = self.bad[-12:], -9.0
            if self.t - chosen >= 3.0 or not self.free(self.way or 0, 3):
                self.choose()
                chosen = self.t
            self.go(LOOK_S)
            if len(self.visited) < 2 or math.dist(self.visited[-1], self.pos) > 1:
                self.visited.append(np.array(self.pos))
            if self.hp < before - leave.HIT or self.fell:
                self.hit()
                chosen = -9.0
            elif self.hp < 0.7 and self.t - self.last_heal > 60 and self.t - self.hurt_at > 5 and not seen:  # fmt: skip
                self.last_heal, self.way = self.t, None
                self.go(7.0)
                if self.t - self.hurt_at > 7:
                    self.count["heals"] += 1
                    self.hp = min(1.0, self.hp + 0.35)
                else:
                    self.hit()
            before = self.hp
        return {"fallen": self.fallen / hours, "squares": len(self.cells) / hours, **{k: v / hours for k, v in self.count.items()}}  # fmt: skip


def one(job) -> dict:
    seed, name, rule, harsh = job
    return {"seed": seed, "rule": name, "harsh": harsh, **Hour(seed, rule, harsh).play()}  # fmt: skip


def table(rows) -> None:
    for harsh in (False, True):
        for name in dict.fromkeys(r["rule"] for r in rows):
            x = [r for r in rows if r["rule"] == name and r["harsh"] == harsh]
            if x:
                print("harsh " if harsh else "normal", f"{name:34}", " ".join(f"{k} {sum(r[k] for r in x) / len(x):.1f}" for k in x[0] if k not in ("seed", "rule", "harsh")), flush=True)  # fmt: skip


RULES = {
    "today: 12 s, then teleport": {},
    "6 s": {"hurry": 6.0},
    "teleport below 50 %": {"low": 0.5},
    "statue below 60 %": {"statue": 0.6},
    "statue below 70 %": {"statue": 0.7},
    "statue below 80 %": {"statue": 0.8},
    "berth, 1 look": {"berth": 1},
    "berth, 2 looks": {"berth": 2},
    "berth 1, below 50 %": {"berth": 1, "low": 0.5},
    "berth 1, statue 70 %": {"berth": 1, "statue": 0.7},
    "berth 1, 6 s, below 50, statue 70": {
        "berth": 1,
        "hurry": 6.0,
        "low": 0.5,
        "statue": 0.7,
    },
}


def play(seeds, rules, both=(False, True)) -> list:
    from multiprocessing import Pool

    with Pool(4) as p:
        return p.map(one, [(s, n, r, h) for s in seeds for n, r in rules.items() for h in both], chunksize=1)  # fmt: skip


if __name__ == "__main__":
    what, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    if what == "try":
        table(
            play(range(a, b), RULES, (True,) if "harsh" in sys.argv else (False, True))
        )
    else:
        from chosen import CHOSEN

        out = Path(sys.argv[4])
        if out.exists():
            raise SystemExit(f"{out} is already there: the test is played once")
        rows = play(range(a, b), {"today": {}, **CHOSEN})
        out.write_text(json.dumps(rows))
        table(rows)
