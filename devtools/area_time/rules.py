"""When to leave an area so that the whole night brings most new squares: rules played over logs of walk.py (or of real runs in the same form). Dev only.

    python devtools/area_time/rules.py LOG.jsonl [--jump 25] [--hours 6] [--nights 400] [--only a,b]

A night draws areas from the log at random, with putting back (a new area each time). A rule only decides where a log is cut: every rule sees the same nights. A walk
that ended by itself ("could not leave the rocks") forces a jump under every rule.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np

STEP = 5.0  # seconds between two looks at the rule


def rate(found, now, window) -> float:
    """New squares a minute in the last ``window`` seconds."""
    return float((np.searchsorted(found, now, "right") - np.searchsorted(found, now - window, "right")) * 60 / window)  # fmt: skip


def rule(name: str):
    """leave(found, now, end) -> bool.  "150/8": fewer than 8 a minute over 150 s; "a|b": either; "dry90": nothing for 90 s; "best120/0.5": below half of the best
    120 seconds of this area; "stay": never; "fix300": after 300 seconds; "own120": below what the night has brought so far, jumps included."""
    parts = []
    for p in name.split("|"):
        if p == "stay":
            parts.append(lambda f, t, own: False)
        elif m := re.fullmatch(r"dry(\d+)", p):
            parts.append(lambda f, t, own, s=float(m[1]): t >= s and not len(f[(f > t - s) & (f <= t)]))  # fmt: skip
        elif m := re.fullmatch(r"fix(\d+)", p):
            parts.append(lambda f, t, own, s=float(m[1]): t >= s)
        elif m := re.fullmatch(r"best(\d+)/([\d.]+)", p):
            w, k = float(m[1]), float(m[2])
            parts.append(lambda f, t, own, w=w, k=k: t >= w and rate(f, t, w) < k * max(rate(f, x, w) for x in np.arange(w, t + 1, 15)))  # fmt: skip
        elif m := re.fullmatch(r"own(\d+)", p):
            w = float(m[1])
            parts.append(lambda f, t, own, w=w: t >= w and rate(f, t, w) < own)
        elif m := re.fullmatch(r"(\d+)/([\d.]+)", p):
            w, k = float(m[1]), float(m[2])
            parts.append(lambda f, t, own, w=w, k=k: t >= w and rate(f, t, w) < k)
        else:
            raise SystemExit(f"no such rule: {p}")
    return lambda f, t, own: any(q(f, t, own) for q in parts)


TODAY = "150/8|dry90"
RULES = [TODAY, "stay", "dry90", "dry60", "60/8|dry90", "90/8|dry90", "90/10|dry90", "120/8|dry90", "120/10|dry90", "120/12|dry90", "150/10|dry90", "150/12|dry90",
         "150/14|dry90", "best120/0.4|dry90", "best120/0.6|dry90", "own120|dry90", "own150|dry90", "fix180", "fix300", "fix600"]  # fmt: skip


class Areas:
    def __init__(self, rows):
        self.rows = [(np.array(r["found"], float), r["minutes"] * 60, r["ended"]) for r in rows]  # fmt: skip
        self.cuts: dict = {}

    def cut(self, k: int, name: str, leave, own: float) -> tuple:
        """(seconds stayed, squares found)."""
        key = (k, name, round(own) if "own" in name else 0)
        if key not in self.cuts:
            f, end, _ = self.rows[k]
            t = STEP
            while t < end and not leave(f, t, own):
                t += STEP
            t = min(t, end)
            self.cuts[key] = (t, int(np.searchsorted(f, t, "right")))
        return self.cuts[key]


def night(areas: Areas, name: str, order, jump: float, seconds: float) -> tuple:
    leave, t, squares, moves = rule(name), 0.0, 0, 0
    for k in order:
        own = squares * 60 / t if t > 600 else 8.0  # what the night has brought so far
        stay, n = areas.cut(int(k), name, leave, own)
        if t + stay >= seconds:
            f = areas.rows[int(k)][0]
            return squares + int(np.searchsorted(f, seconds - t, "right")), moves
        t, squares, moves = t + stay + jump, squares + n, moves + 1
        if t >= seconds:
            break
    return squares, moves


def scarce(areas: Areas, name: str, order, jump: float, seconds: float) -> tuple:
    """A night with only the areas of ``order`` to go to: when all were left once she goes round again and walks on where she stopped, under the same rule from there."""
    leave, t, squares, moves = rule(name), 0.0, 0, 0
    at = dict.fromkeys(range(len(order)), 0.0)  # how far each area is walked
    open_ = list(at)
    while open_ and t < seconds:
        for i in list(open_):
            f, end, _ = areas.rows[int(order[i])]
            own = squares * 60 / t if t > 600 else 8.0
            begin = at[i]
            x = begin + STEP
            here = f[f > begin] - begin  # the rule sees only this visit
            while x < end and not leave(here, x - begin, own):
                x += STEP
            x = min(x, end, begin + seconds - t)
            squares += int(np.searchsorted(f, x, "right") - np.searchsorted(f, begin, "right"))  # fmt: skip
            at[i] = x
            t += x - begin + jump
            moves += 1
            if x >= end:
                open_.remove(i)
            if t >= seconds:
                break
    return squares, moves


def play(rows, names, jump=25.0, hours=6.0, nights=400, seed=1, only=0) -> dict:
    """Squares a minute of every rule, and against today's: the mean difference and its 95 % range when the AREAS are drawn anew (few areas, not few nights, are the doubt)."""
    r = np.random.default_rng(seed)
    areas = Areas(rows)
    n, out = len(rows), {k: [] for k in names}
    moves = {k: [] for k in names}
    for _ in range(nights):
        have = r.integers(0, n, n)  # which areas there are in this drawing
        order = have[r.integers(0, n, only or 2000)]
        for k in names:
            s, m = (scarce if only else night)(areas, k, order, jump, hours * 3600)
            out[k].append(s / hours / 60)
            moves[k].append(m / hours)
    base = np.array(out[TODAY])
    return {k: {"a_minute": round(float(np.mean(v)), 2), "against_today": round(float((v - base).mean()), 2), "range": [round(float(x), 2) for x in np.percentile(v - base, (2.5, 97.5))],
                "jumps_an_hour": round(float(np.mean(moves[k])), 1)} for k, v in ((k, np.array(v)) for k, v in out.items())}  # fmt: skip


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log", type=Path)
    ap.add_argument("--jump", type=float, default=25.0)
    ap.add_argument("--hours", type=float, default=6.0)
    ap.add_argument("--nights", type=int, default=300)
    ap.add_argument("--only", default="")
    ap.add_argument("--areas", type=int, default=0, help="so many areas to go to in the whole night; 0: always a fresh one")  # fmt: skip
    a = ap.parse_args()
    rows = [json.loads(x) for x in a.log.read_text().splitlines()]
    names = [TODAY] + [x for x in (a.only.split(",") if a.only else RULES) if x != TODAY]  # fmt: skip
    table = play(rows, names, a.jump, a.hours, a.nights, only=a.areas)
    print(f"{len(rows)} areas, a jump {a.jump:.0f} s")
    for k, v in sorted(table.items(), key=lambda x: -x[1]["a_minute"]):
        print(f"{k:22}", json.dumps(v))
