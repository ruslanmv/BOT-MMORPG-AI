"""A made-up fight against a group, to find mistakes in the focus rules (dev only). Its numbers say nothing about a real game.

    python devtools/combat/ring.py [FIRST END]       # focus mode against the way leave.fight_back fights today

Enemies come from all sides, swing 0.5 s before they hit, and hit whoever is still within 2.2 m. The picture shows 80 degrees; a look misses a bar
on 1 of 8; a bar gets shorter with the health, and ``healthbar.find`` does not see one below half. A dash protects for 0.3 s.
bad eyes: bars below half are never seen, 1 look in 10 shows no bar at all, and directions are up to 5 degrees off.
harsh: hits hurt 1.5 times as much, a dash protects half as long, 3 of 10 bars are missed."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from focus import VIEW, Focus  # noqa: E402

DT, BAR, SHORT = 0.05, 50 / 1280, 24.5 / 1280
GROUPS = {"1 small": ["small"], "2 small": ["small"] * 2, "3 small": ["small"] * 3, "4 small": ["small"] * 4, "1 strong": ["strong"], "1 strong, 2 small": ["strong", "small", "small"]}  # fmt: skip
KINDS = {
    "small": (3.0, 0.05, 3.2),
    "strong": (12.0, 0.13, 3.6),
}  # life (one hit takes 0.45), health per hit, metres a second


def turn(a):
    return (a + 180) % 360 - 180


class Ring:
    blank, off, never = 0.0, 0.0, 0.0  # bad eyes

    def __init__(self, seed: int, group: str, harsh: bool = False):
        self.missed, self.dash, self.pain = (0.3, 0.15, 1.5) if harsh else (0.125, 0.3, 1.0)  # fmt: skip
        self.r = np.random.default_rng(seed)
        self.pos, self.face, self.health, self.t = np.zeros(2), 0.0, 1.0, 0.0
        self.foes, self.safe, self.skill, self.burst, self.hurt = [], -9.0, 0.0, 6.0, -9.0  # fmt: skip
        middle = self.r.uniform(-30, 30)
        for i, k in enumerate(GROUPS[group]):
            a, d = math.radians(middle + self.r.uniform(-50, 50)), self.r.uniform(4, 9)
            life = KINDS[k][0] * (1.0 if self.r.random() < 0.5 else self.r.uniform(0.35, 1.0))  # fmt: skip
            self.foes.append({"pos": d * np.array([math.cos(a), math.sin(a)]), "kind": k, "life": life, "swing": None, "next": 0.5 + self.r.random()})  # fmt: skip

    def bearing(self, p):
        d = p - self.pos
        return turn(math.degrees(math.atan2(d[1], d[0])) - self.face)

    def boxes(self, short=SHORT):
        out, short = [], max(short, self.never)
        if self.blank and self.r.random() < self.blank:
            return out
        for f in self.foes:
            b, share = self.bearing(f["pos"]), f["life"] / KINDS[f["kind"]][0]
            wide = BAR * (1.0 if f["kind"] == "small" else 1.4)
            if (
                abs(b) < VIEW / 2 - 2
                and self.r.random() > self.missed
                and wide * share >= short
            ):
                left = (
                    (b + self.r.uniform(-self.off, self.off)) / VIEW
                    + 0.5
                    - wide / 2
                    + self.r.normal(0, 0.001)
                )
                out.append((left, 0.4, left + wide * share, 0.406))
        return out

    def run(self, seconds: float, way=None, speed=5.0) -> None:
        for _ in range(round(seconds / DT)):
            self.t += DT
            if way is not None:
                a = math.radians(self.face + way)
                self.pos = self.pos + speed * DT * np.array([math.cos(a), math.sin(a)])
            for f in self.foes:
                _, hurt, fast = KINDS[f["kind"]]
                d = self.pos - f["pos"]
                far = float(np.hypot(*d))
                if f["swing"] is not None:
                    if self.t >= f["swing"]:
                        if far < 2.2 and self.t > self.safe:
                            self.health -= hurt * self.pain
                            self.hurt = self.t
                        f["swing"], f["next"] = None, self.t + self.r.uniform(1.0, 2.0)
                elif far > 1.6:
                    f["pos"] = f["pos"] + d / far * fast * DT
                elif self.t >= f["next"]:
                    f["swing"] = self.t + 0.5

    def hit(self, power=0.45, wide=60, reach=2.6, everyone=False) -> None:
        near = sorted((f for f in self.foes if np.hypot(*(f["pos"] - self.pos)) < reach and abs(self.bearing(f["pos"])) < wide), key=lambda f: abs(self.bearing(f["pos"])))  # fmt: skip
        for f in near if everyone else near[:1]:
            f["life"] -= power
        self.foes = [f for f in self.foes if f["life"] > 0]


WAYS = list(range(-180, 180, 45))


def focus(w: Ring, short=True, seconds=60, skills=True) -> None:
    f = Focus(bar_full=BAR)
    while w.foes and w.health > 0 and w.t < seconds:
        boxes = w.boxes()
        f.see(w.t, boxes + [b for b in (f.near(w.boxes(0.006)) if short else []) if all(abs(b[0] - x[0]) > 0.01 for x in boxes)])  # fmt: skip
        nearest = min(np.hypot(*(x["pos"] - w.pos)) for x in w.foes)
        do, v = f.act(w.t, w.t - w.hurt < 0.3, WAYS, skills and w.t >= w.skill, skills and w.t >= w.burst, nearest < 2.4)  # fmt: skip
        if do in ("turn", "search"):
            w.face = turn(w.face + v)
            f.turned(v)
            w.run(0.15)
        elif do == "dash":
            w.safe = w.t + w.dash
            w.run(0.35, v, 9.0)
        elif do == "walk":
            w.run(0.3, v)
        elif do == "hit":
            w.hit()
            w.run(0.35)
        else:
            w.hit(1.8 if do == "skill" else 3.0, 180, 4.0, True)
            w.skill, w.burst = (
                (w.t + 8, w.burst) if do == "skill" else (w.skill, w.t + 20)
            )
            w.safe = w.t + (0.8 if do == "burst" else 0)
            w.run(0.6 if do == "skill" else 1.0)


def today(w: Ring, seconds=60, short=SHORT) -> None:
    """leave.fight_back: the bar nearest to the middle, a click, a step after three; the skill once at the start."""
    w.hit(1.8, 180, 4.0, True)
    w.run(1.0)
    clicks = turns = 0
    while w.foes and w.health > 0 and w.t < seconds:
        b = w.boxes(short)
        if not b:
            turns += 1
            if turns < 8:
                w.face = turn(w.face + 70)
            w.run(0.4)
            continue
        turns, side = 0, min((((x[0] + x[2]) / 2 - 0.5) * VIEW for x in b), key=abs)
        if abs(side) > 8:
            w.face = turn(w.face + side)
            w.run(0.1)
        w.hit()
        clicks += 1
        if clicks % 3 == 0:
            w.run(0.3, 0)
        w.run(0.35)


def table(how, seeds, harsh=False, bad=False) -> dict:
    out = {}
    for g in GROUPS:
        r = []
        for k in seeds:
            w = Ring(k, g, harsh)
            if bad:
                w.blank, w.off, w.never = 0.1, 5.0, SHORT
            how(w)
            r.append((not w.foes and w.health > 0, 1 - max(0.0, w.health), w.t))
        won, lost, t = zip(*r)
        out[g] = {"won": round(float(np.mean(won)), 2), "health_lost": round(float(np.mean(lost)), 2), "seconds": round(float(np.mean(t)), 1)}  # fmt: skip
    return out


def main(first=1, end=101) -> None:
    seeds = range(int(first), int(end))
    ways = {"today": today, "today, if it saw every bar": lambda w: today(w, short=0.0), "focus": focus, "focus, blind for short bars": lambda w: focus(w, False)}  # fmt: skip
    for harsh in (False, True):
        for name, how in ways.items():
            for g, r in table(how, seeds, harsh).items():
                print(
                    json.dumps({"harsh": harsh, "how": name, "group": g, **r}),
                    flush=True,
                )


def bad_eyes(first, end) -> None:
    for harsh in (False, True):
        for name, how in (
            ("today, good eyes", None),
            ("today", today),
            ("focus", focus),
            ("focus, no skill and no burst", lambda w: focus(w, skills=False)),
        ):
            bad = how is not None
            for g, r in table(how or (lambda w: today(w, short=0.0)), range(int(first), int(end)), harsh, bad).items():  # fmt: skip
                print(json.dumps({"harsh": harsh, "how": name, "bad_eyes": bad, "group": g, **r}), flush=True)  # fmt: skip


if __name__ == "__main__":
    bad_eyes(*sys.argv[2:]) if sys.argv[1:2] == ["bad"] else main(*sys.argv[1:])
