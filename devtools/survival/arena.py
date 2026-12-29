"""A made-up walk with enemies, to find mistakes in the survival rules (dev only). Its numbers say nothing about a real game.

    python devtools/survival/arena.py [--walks 1-100]      # survival mode against "always fight" and "never fight"

Eyes in the arena make mistakes on purpose: they miss an enemy on 1 look in 5, call 1 strong enemy in 20 "small" (for as long as
it is there), and guess distances 15% wrong. Health is read 1% wrong. Walks 1-200 are for practice; 9301-9400 are for the one test.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import survival as sv  # noqa: E402

DT, GOAL, RUN = 0.2, 400.0, 5.0
KINDS = {"small": (3.0, 0.05, 3.2), "strong": (22.0, 0.22, 4.6)}  # hits to beat it, health per hit, speed (m/s)


class Walk:
    """The player walks 400 m to the right. Groups of enemies stand along the way and chase whoever comes closer than 15 m."""

    def __init__(self, seed: int, fooled: float = 0.05):
        self.r = np.random.default_rng(seed)
        self.pos, self.face, self.health, self.t = np.zeros(2), 0.0, 1.0, 0.0
        self.foes, self.skill, self.safe_until, self.fights, self.wrong_fights = [], 0.0, 0.0, 0, 0
        x = 40.0
        while x < GOAL - 20:
            kind, n = [("small", 1), ("small", 2), ("small", 4), ("strong", 1)][int(self.r.choice(4, p=[0.4, 0.25, 0.15, 0.2]))]
            for _ in range(n):
                self.foes.append({"pos": np.array([x, self.r.uniform(-8, 8)]) + self.r.uniform(-2, 2, 2), "kind": kind, "life": KINDS[kind][0],
                                  "looks": "small" if kind == "small" or self.r.random() < fooled else "strong", "next": 0.0, "home": None})  # fmt: skip
                self.foes[-1]["home"] = self.foes[-1]["pos"].copy()
            x += self.r.uniform(45, 90)

    def _bearing(self, p) -> float:
        d = p - self.pos
        return (math.degrees(math.atan2(d[1], d[0])) - self.face + 180) % 360 - 180

    def look(self) -> sv.Seen:
        seen = []
        for f in self.foes:
            d = float(np.hypot(*(f["pos"] - self.pos)))
            b = self._bearing(f["pos"])
            if d < 30 and abs(b) < 55 and self.r.random() > 0.2:
                seen.append(sv.Enemy(b, d * self.r.uniform(0.85, 1.15), f["looks"], 0.9))
        ways = [w for w in range(-180, 180, 45) if self.r.random() > 0.15]
        h = float(np.clip(self.health + self.r.normal(0, 0.01), 0, 1))
        return sv.Seen(self.t, h, seen, ways_out=ways, skill_ready=self.t >= self.skill)

    def step(self, move=None, act="") -> None:
        """``move``: degrees in the world, or None. ``act``: hit, skill, dodge."""
        self.t += DT
        if move is not None:
            a = math.radians(move)
            self.face = move
            self.pos = self.pos + RUN * (2.0 if act == "dodge" else 1.0) * DT * np.array([math.cos(a), math.sin(a)])
        if act == "dodge":
            self.safe_until = self.t + 0.4
        if act in ("hit", "skill"):
            near = [f for f in self.foes if np.hypot(*(f["pos"] - self.pos)) < 3 and abs(self._bearing(f["pos"])) < 60]
            for f in near if act == "skill" else near[:1]:
                f["life"] -= 3.0 if act == "skill" else 0.45
            if act == "skill":
                self.skill = self.t + 8
        self.foes = [f for f in self.foes if f["life"] > 0]
        for f in self.foes:
            _, hurt, speed = KINDS[f["kind"]]
            d = self.pos - f["pos"]
            far = float(np.hypot(*d))
            if far < 15 and np.hypot(*(f["pos"] - f["home"])) < 30:  # they give up far from home
                if far > 1.8:
                    f["pos"] = f["pos"] + d / far * speed * DT
                elif self.t >= f["next"]:
                    f["next"] = self.t + 1.6
                    if self.t > self.safe_until and self.r.random() < 0.7:
                        self.health -= hurt
        self.health = min(1.0, self.health + 0.002 * DT)


def play(seed: int, how: str, fooled: float = 0.05) -> dict:
    """how: "survival", "always" (fights everything it sees) or "never" (walks around, runs when hit)."""
    w = Walk(seed, fooled)
    lim = sv.Limits(fight_allowed=how != "never", eyes_passed=True)
    if how == "always":
        lim = sv.Limits(True, True, start_health=0, leave_health=-1, stop_health=-1, most_enemies=99, sure=0, looks=1, fight_s=1e9,
                        rest_s=0, fast_loss=9, first_guess=0, run_when_hit=False)  # fmt: skip
    mind, hands, before = sv.Survival(lim), sv.Fighter(), sv.EXPLORE
    won = lost_fights = 0
    while w.t < 400 and w.health > 0 and w.pos[0] < GOAL:
        s = w.look()
        if how == "always":  # it does not know "unknown" or "strong"
            for e in s.enemies:
                e.kind = "small"
        mode = mind.decide(s)
        if mode == sv.FIGHT and before != sv.FIGHT:
            w.fights += 1
            close = [f for f in w.foes if np.hypot(*(f["pos"] - w.pos)) < 25]
            w.wrong_fights += len(close) > 2 or any(f["kind"] == "strong" for f in close)
        if before == sv.FIGHT and mode != sv.FIGHT:
            won, lost_fights = won + (mode in (sv.EXPLORE, sv.AVOID)), lost_fights + (mode in (sv.ESCAPE, sv.STOP))
        before = mode
        if mode == sv.STOP:
            break
        home = math.degrees(math.atan2(-w.pos[1] * 0.02, 1))
        if mode == sv.LOOK:
            w.step()
        elif mode == sv.FIGHT:
            do, v = hands.act(s)
            if do == "turn":
                w.face += v
                w.step()
            else:
                w.step(w.face if do == "walk" else w.face + v if do == "dodge" else None, do)
        elif mode in (sv.ESCAPE, sv.AVOID):
            out = sv.way_out(s)
            if mode == sv.AVOID and s.enemies:  # around it: past its side, never straight at it
                e = min(s.enemies, key=lambda e: e.distance)
                side = -1 if e.bearing > 0 else 1
                move = w.face + e.bearing + side * (100 if e.distance < 16 else 65)
            elif mode == sv.AVOID:
                move = w.face
            else:
                move = w.face + (out if out is not None and s.enemies else 0)
            w.step(move)
        else:
            w.step(home)
    end = "fainted" if w.health <= 0 else "arrived" if w.pos[0] >= GOAL else "stopped" if before == sv.STOP else "time"
    return {"walk": seed, "how": how, "end": end, "health": round(max(0, w.health), 2), "seconds": round(w.t), "fights": w.fights,
            "won": won, "left": lost_fights, "wrong_fights": int(w.wrong_fights), "why": mind.why}  # fmt: skip


def table(rows) -> dict:
    n, f = len(rows), sum(r["fights"] for r in rows)
    ends = {k: sum(r["end"] == k for r in rows) for k in ("arrived", "stopped", "time", "fainted")}
    return {"walks": n, **ends, "fights": f, "won": sum(r["won"] for r in rows), "left_early": sum(r["left"] for r in rows),
            "wrong_fights": sum(r["wrong_fights"] for r in rows)}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--walks", default="1-100")
    ap.add_argument("--fooled", type=float, default=0.05, help="share of strong enemies the eyes call small")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    lo, hi = map(int, a.walks.split("-"))
    for how in ("survival", "always", "never"):
        rows = [play(s, how, a.fooled) for s in range(lo, hi + 1)]
        print(how, json.dumps(table(rows)), flush=True)
        for r in rows if a.show else ():
            if how == "survival" and (r["end"] != "arrived" or r["wrong_fights"]):
                print("  ", json.dumps(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
