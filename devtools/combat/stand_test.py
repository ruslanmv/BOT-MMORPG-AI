"""The real ``survival/leave.fight_back`` against the made-up groups of ring.py: today's careful rule against the owner's (2026-12-29: fight,
heal at 40 %, get away only below 10 %), and how much the flee limit matters. Dev only; made-up enemies, so it says which rule is better, not
how often somebody really falls.

    python devtools/combat/stand_test.py [FIRST END]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "survival")]
import leave  # noqa: E402
from focus import VIEW, Focus  # noqa: E402
from ring import BAR, GROUPS, Ring, turn  # noqa: E402

FIGHTER, HEALER = 1, 4
HEALS = (0.10, 0.25)  # her skill and her burst, given to whoever is out; the PC measured 34 -> 75 % once for both together
RULES = {
    "today": (leave.CAREFUL, 0),
    "the owner's": (leave.STAND, HEALER),
    "the owner's, no healer": (leave.STAND, 0),
    "the owner's, away below 20 %": (leave.STAND._replace(weak=0.2), HEALER),
    "the owner's, away below 30 %": (leave.STAND._replace(weak=0.3), HEALER),
}


class Team(Ring):
    """Ring with two people: hits count for whoever is out."""

    def __init__(self, *a):
        super().__init__(*a)
        self.team, self.out, self.fell, self.ready = {FIGHTER: 1.0, HEALER: 1.0}, FIGHTER, [], {}

    def run(self, seconds, way=None, speed=5.0):
        super().run(seconds, way, speed)
        if self.health <= 0:  # the next one comes in by itself
            self.fell.append(self.out)
            self.team[self.out] = 0.0
            self.out = HEALER if self.out == FIGHTER else FIGHTER
            self.health = self.team[self.out]

    def key(self, name):
        if name in "1234" and self.team.get(int(name), 0) > 0 and int(name) != self.out:
            self.team[self.out], self.out = self.health, int(name)
            self.health = self.team[self.out]
        elif name in "eq" and self.t >= self.ready.get((self.out, name), 0):
            self.ready[self.out, name] = self.t + (12 if name == "e" else 20)
            if self.out == HEALER:  # both heal the one who is out; the skill goes on healing the next one a little
                for k in self.team:
                    self.team[k] = min(1.0, self.team[k] + HEALS[name == "q"]) if self.team[k] > 0 else 0.0
                self.health = min(1.0, self.health + HEALS[name == "q"])
            else:
                self.hit(1.8 if name == "e" else 3.0, 180, 4.0, True)


def play(seed, group, harsh, rule, healer) -> dict:
    w = Team(seed, group, harsh)

    def look():
        boxes = w.boxes()
        # an arrow for everybody who is not in the picture
        arrows = [round(w.bearing(f["pos"])) for f in w.foes if abs(w.bearing(f["pos"])) > VIEW / 2]
        dead = len(w.fell) == 2
        ways = [((b[0] + b[2]) / 2 - 0.5) * VIEW for b in boxes]
        return {"health": None if dead else w.health, "walking": not dead, "bars": ways, "boxes": boxes, "pos": None, "arrows": arrows if rule.always and not boxes else [], "short": w.boxes(0.006) if not boxes else []}  # fmt: skip

    def send(what, **k):
        if what == "mouse":
            w.face = turn(w.face + k["dx"] / leave.COUNTS)
        elif what == "key":
            w.key(k["name"])
        elif what == "click":
            w.hit()
        elif what == "hold":
            w.run(k["seconds"], 0)
        return {"ok": True}

    def keep(bars, degrees):  # past the nearest enemy, not standing next to it
        w.face = turn(w.face + degrees)
        side = min(bars, key=abs, default=0.0)
        w.run(0.2, 90 if side < 0 else -90)

    def go(way, dash):
        if dash:
            w.safe = w.t + w.dash
        w.run(0.05, turn(way), 9.0 if dash else 5.0)
        return {"ok": True}

    f = leave.fight_back(look, send, lambda: w.t, w.run, FIGHTER, lambda: 0.0, keep=keep, focus=Focus(BAR),
                         ways=lambda: list(range(-180, 180, 45)), go=go, rule=rule, healer=healer)  # fmt: skip
    fought = w.t
    if w.foes and len(w.fell) < 2:  # away: straight away from the middle of them, 15 seconds
        for _ in range(75):
            w.run(0.2, turn(w.bearing(np.mean([x["pos"] for x in w.foes], axis=0)) + 180))
    return {"won": not w.foes and not w.fell, "fell": len(w.fell), "end": f["end"], "health": w.health, "heals": f["heals"], "seconds": fought}  # fmt: skip


def main(first=1, end=101) -> None:
    for harsh in (False, True):
        for group in GROUPS:
            for name, (rule, healer) in RULES.items():
                r = [play(k, group, harsh, rule, healer) for k in range(int(first), int(end))]
                print(json.dumps({"harsh": harsh, "group": group, "rule": name, "won": round(np.mean([x["won"] for x in r]), 2),
                                  "somebody_fell": round(np.mean([x["fell"] > 0 for x in r]), 2), "seconds": round(np.mean([x["seconds"] for x in r]), 1),
                                  "heals": round(np.mean([x["heals"] for x in r]), 1)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
