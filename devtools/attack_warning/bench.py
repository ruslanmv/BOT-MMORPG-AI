"""Made-up minutes to find mistakes in the attack warning (dev only). Its numbers say nothing about a real game.

    python devtools/attack_warning/bench.py [FIRST END]

Attacks: an enemy comes and hits every 1.6 s (7 of 10 land). Calm minutes hold what fools a warning: a fall, burning ground,
rain with a harmless enemy in sight, one wrong health reading, a character switch, a healer. The eyes miss a sign on 1 look in 4 and see one
that is not there on 1 look in 200. Compared with the rule of today: health fell between steady readings (survival.py)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge import Judge, Signs  # noqa: E402

DT = 0.2
CALM = ("nothing", "fall", "burning ground", "rain, harmless enemy", "wrong reading", "switch", "healed")  # fmt: skip


def minute(seed: int, kind: str, eyes=("marker", "status", "numbers")):
    """(looks, time of the first try to hit or None, times of the hits)"""
    r = np.random.default_rng(seed * 100 + len(kind))
    h, out, first, hits, start = 0.95, [], None, [], r.uniform(15, 30)
    step, following = 1.6, start + 1.6 * r.random()
    far = kind == "attack from behind"
    for i in range(int(60 / DT)):
        t, hurt, bars, marker, status, wrong = i * DT, False, [], None, False, None
        if kind.startswith("attack"):
            if start - 2.0 <= t < start + 12:  # it comes
                where = float(r.normal(150 if far else 20, 8))
                bars, marker = ([] if far else [where]), where
            if start <= t < start + 12 and t >= following:
                following += step
                first = t if first is None else first
                if r.random() < 0.7:
                    h, hurt, status = h - r.uniform(0.03, 0.12), True, r.random() < 0.3
                    hits.append(t)
        elif abs(t - start) < DT / 2:
            if kind == "fall":
                h, hurt = h - r.uniform(0.1, 0.4), True
            elif kind == "wrong reading":
                wrong = h - r.uniform(0.1, 0.6)
            elif kind == "switch":
                h = r.uniform(0.3, 0.7)
            elif kind == "healed":
                h = 1.0
        if kind == "burning ground" and start < t < start + 1.5 and i % 5 == 0:
            h, hurt, status = h - 0.03, True, True
        if kind == "rain, harmless enemy":
            status, bars = True, [30.0] if start < t < start + 20 else []
        h = max(0.05, h)

        def see(there, real):
            return real if there and r.random() > 0.25 else None

        ghost = r.random(4) < 0.005
        hurt_shown = hurt or (out and out[-1][1] and r.random() < 0.7)
        s = Signs(
            t, float(np.clip(h + r.normal(0, 0.006), 0, 1)) if wrong is None else wrong
        )
        if r.random() < 0.03:
            s.health = None
        s.bars = [b for b in bars if see(True, 1)] or ([float(r.uniform(-40, 40))] if ghost[0] else [])  # fmt: skip
        if "marker" in eyes:
            s.marker = see(marker is not None, marker) if not ghost[1] else float(r.uniform(-180, 180))  # fmt: skip
        s.status = "status" in eyes and bool(see(status, 1) or ghost[2])
        s.numbers = "numbers" in eyes and bool(see(hurt_shown, 1) or ghost[3])
        out.append((s, hurt))
    return [s for s, _ in out], first, hits


class Today:
    """survival.py: the middle of three readings fell by more than 2.5 % within a second."""

    def __init__(self):
        self.raw, self.health, self.loss = [], [], -1e9

    def look(self, s):
        if s.health is not None:
            self.raw = (self.raw + [s.health])[-3:]
            steady = sorted(self.raw)[len(self.raw) // 2]
            old = [h for t, h in self.health if t >= s.t - 1.0] or [h for _, h in self.health[-1:]]  # fmt: skip
            if old and steady < max(old) - 0.025:
                self.loss = s.t
            self.health = [x for x in self.health if x[0] >= s.t - 3] + [(s.t, steady)]
        return s.t - self.loss < 3.0


def score(judge, seeds, eyes) -> dict:
    """judge() -> object with look(signs) -> bool."""
    late, missed, n, false, minutes, by = [], 0, 0, 0, 0, {}
    for k in seeds:
        for kind in ("attack", "attack from behind"):
            looks, first, hits = minute(k, kind, eyes)
            j, at = judge(), None
            for s in looks:
                if j.look(s) and s.t >= first - 2.2 and at is None:
                    at = s.t
            n += 1
            if at is None or at > first + 12:
                missed += 1
            else:
                late.append(at - (hits[0] if hits else first))
        for kind in CALM:
            j, on = judge(), False
            for s in minute(k, kind, eyes)[0]:
                now = j.look(s)
                if now and not on:
                    false += 1
                    by[kind] = by.get(kind, 0) + 1
                on = now
            minutes += 1
    return {"attacks": n, "missed": missed, "seconds_after_first_hit": {"middle": round(float(np.median(late)), 1), "9 of 10": round(float(np.quantile(late, 0.9)), 1)},
            "false_in_100_calm_minutes": round(100 * false / minutes, 1), "false_by_kind": by}  # fmt: skip


def main(first=1, end=101) -> None:
    seeds = range(int(first), int(end))

    class New(Judge):
        def look(self, s):
            a = super().look(s)
            return a.keep_moving if self.first_step else a.attacked and not a.unseen

        first_step = False

    class Moving(New):
        first_step = True

    everything = ("marker", "status", "numbers")
    rows = [("today: health only", Today, ())]
    for what, eyes in (("health and bars", ()), ("and the enemy mark", ("marker",)), ("all signs", everything)):  # fmt: skip
        rows += [(f"keep moving, {what}", Moving, eyes), (f"surely an enemy, {what}", New, eyes)]  # fmt: skip
    for name, judge, eyes in rows:
        print(json.dumps({"judge": name, **score(judge, seeds, eyes)}), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
