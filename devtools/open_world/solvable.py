"""The numbers behind docs/math-autonomous-play.md: what limits the marker walk, and what each improvement can give at most.

    python devtools/open_world/solvable.py collect --runs .dev-data/open_world/map-practice-{1,2,3} --out docs/open-world-results/map-practice-falls.jsonl
    python devtools/open_world/solvable.py report --runs docs/open-world-results/map-practice-falls.jsonl
    python devtools/open_world/solvable.py proof

report: from recorded practice runs, with ranges from drawing whole places again (the three rounds of one place belong together).
proof: small random worlds with walls and holes. An explorer that believes unknown ground is free and remembers what it met.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
from pathlib import Path

FALL = 3.0  # metres down within one second
SPEED = 4.0  # metres a second


def collect(folders, out) -> None:
    rows = []
    for k, d in enumerate(map(Path, folders), 1):
        for line in (d / "results.jsonl").read_text().splitlines():
            r = json.loads(line)
            t = json.loads((d / f"{r['seed']}-{r['player']}.trace.json").read_text())
            drops = [b[0] for a, b in zip(t, t[1:]) if a[2] - b[2] > FALL]
            rows.append({"round": k, "seed": r["seed"], "arrived": r["arrived"], "fell_at_s": drops[0] if drops else None, "seconds": r["seconds"], "way_m": r["way_m"], "straight_m": r["straight_m"]})  # fmt: skip
    Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows))


def shares(rows) -> dict:
    fell = [r["arrived"] for r in rows if r["fell_at_s"] is not None]
    dry = [r["arrived"] for r in rows if r["fell_at_s"] is None]
    return {"fall": len(fell) / len(rows), "after_fall": sum(fell) / max(1, len(fell)), "no_fall": sum(dry) / max(1, len(dry))}  # fmt: skip


def arrive(s, *, seen=0.0, out=None, rest=None) -> float:
    """Chance to arrive when a share ``seen`` of the falls is avoided, falls end well with chance ``out``, the rest with ``rest``."""
    fall = s["fall"] * (1 - seen)
    a, b = s["after_fall"] if out is None else out, s["no_fall"] if rest is None else rest  # fmt: skip
    return fall * a + (1 - fall) * b


def at_least(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def needed(k: int, n: int, sure: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if at_least(k, n, mid) >= sure else (mid, hi)
    return hi


def report(rows, draws: int = 4000) -> dict:
    places = {}
    for r in rows:
        places.setdefault(r["seed"], []).append(r)
    keys, dice = sorted(places), random.Random(0)
    what = {
        "now": {},
        "sees 70 % of the edges": {"seen": 0.7},
        "never falls": {"seen": 1.0},
        "gets out of half the holes": {"out": 0.5},
        "never falls, and walls cost half as many runs": {"seen": 1.0, "rest": "half"},
        "sees 70 %, out of half, walls half": {"seen": 0.7, "out": 0.5, "rest": "half"},
    }

    def value(s, w):
        w = dict(w)
        if w.get("rest") == "half":
            w["rest"] = 1 - (1 - s["no_fall"]) / 2
        return arrive(s, **w)

    s = shares(rows)
    drawn = [shares([r for k in dice.choices(keys, k=len(keys)) for r in places[k]]) for _ in range(draws)]  # fmt: skip
    table = {}
    for name, w in what.items():
        v = sorted(value(d, w) for d in drawn)
        table[name] = [round(20 * q, 1) for q in (value(s, w), v[draws // 20], v[-draws // 20])]  # fmt: skip
    p = sum(r["arrived"] for r in rows) / len(rows)
    ever = sum(any(r["arrived"] for r in v) for v in places.values())
    n = max(len(v) for v in places.values())
    return {
        "runs": len(rows),
        "arrived": sum(r["arrived"] for r in rows),
        **{k: round(v, 3) for k, v in s.items()},
        "longest_safe_way_s": round(max(r["way_m"] for r in rows) / SPEED),
        "arrivals_of_20 (middle, 5 %, 95 %)": table,
        "chance needed to pass 15 of 20 four times in five": round(needed(15, 20, 0.8), 3),  # fmt: skip
        "chance to pass 15 of 20 as she is now": round(at_least(15, 20, p), 6),
        "places reached at least once": ever,
        "places reached at least once if only luck decided": round(len(keys) * (1 - (1 - p) ** n), 1),  # fmt: skip
    }


def budget(rows, target: float = 0.8, steps: int = 1) -> dict:
    """Chances multiply, so their logarithms add up: what failing may "cost" for the target, and what each cause costs today."""
    p = sum(r["arrived"] for r in rows) / len(rows)
    lost = [r for r in rows if not r["arrived"]]
    falls = sum(r["fell_at_s"] is not None for r in lost) / max(1, len(lost))
    now, may = -math.log(p), -math.log(target)
    return {"today": round(now, 2), "of it with a fall": round(now * falls, 2), "of it without": round(now * (1 - falls), 2), "allowed": round(may, 2),
            "share of today's failures to avoid": round(1 - may / now, 2), "each of the steps must succeed with": round(target ** (1 / steps), 3)}  # fmt: skip


# -- the proof by example --------------------------------------------------------------------------------------------
def world(rng, n=24, walls=0.25, holes=0.06):
    """A square world with walls and holes and a safe way from corner to corner."""
    while True:
        cells = {(i, k): rng.random() for i in range(n) for k in range(n)}
        wall = {c for c, v in cells.items() if v < walls}
        hole = {c for c, v in cells.items() if walls <= v < walls + holes}
        a, b = (0, 0), (n - 1, n - 1)
        for s in (wall, hole):
            s -= {a, b}
        if route(a, b, wall | hole, n):
            return wall, hole, a, b, n


def route(a, b, bad, n):
    """The shortest way over ground not known to be bad."""
    todo, back = [(0, 0, a)], {a: None}
    cost = {a: 0}
    while todo:
        _, c, q = heapq.heappop(todo)
        if q == b:
            out = []
            while q != a:
                out.append(q)
                q = back[q]
            return out[::-1]
        if c > cost[q]:
            continue
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            r = (q[0] + d[0], q[1] + d[1])
            if min(r) < 0 or max(r) >= n or r in bad or c + 1 >= cost.get(r, 1e9):
                continue
            cost[r], back[r] = c + 1, q
            heapq.heappush(todo, (c + 1 + abs(r[0] - b[0]) + abs(r[1] - b[1]), c + 1, r))  # fmt: skip
    return None


def explore(w, rng, sees=0.0, again=0) -> tuple:
    """(arrived, steps). A wall is learned by touching it. A hole is seen beforehand with chance ``sees``, else she falls in;
    then she may start again ``again`` times and still knows the hole."""
    wall, hole, a, b, n = w
    seen = {h for h in hole if rng.random() < sees}
    known, at, steps, way = set(), a, 0, None
    while at != b:
        way = way or route(at, b, known, n)
        if way is None:
            return False, steps
        q = way.pop(0)
        steps += 1
        if q in wall or q in seen:
            known.add(q)
            way = None
        elif q in hole:
            known.add(q)
            way = None
            if again == 0:
                return False, steps
            again, at = again - 1, a
        else:
            at = q
    return True, steps


def proof(worlds: int = 300) -> list:
    rng = random.Random(1)
    ws = [world(rng) for _ in range(worlds)]
    out = []
    for sees, again in ((0, 0), (0.7, 0), (0.95, 0), (1, 0), (0, 3), (0.7, 3), (0, 10**6)):  # fmt: skip
        r = [explore(w, random.Random(i), sees, again) for i, w in enumerate(ws)]
        out.append({"holes seen": sees, "new starts": again if again < 10**6 else "no limit", "arrived": round(sum(x[0] for x in r) / worlds, 3), "most steps": max(x[1] for x in r)})  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["collect", "report", "proof", "budget"])
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.what == "collect":
        return collect(a.runs, a.out)
    if a.what == "proof":
        for r in proof():
            print(json.dumps(r))
        return None
    rows = [json.loads(x) for f in a.runs for x in Path(f).read_text().splitlines()]
    print(json.dumps(budget(rows) if a.what == "budget" else report(rows), indent=1))


if __name__ == "__main__":
    main()
