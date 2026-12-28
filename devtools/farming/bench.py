"""Made-up land with rocks and drops: she explored it once, now she collects. The planned round against simpler ways (README.md; dev only).

python devtools/farming/bench.py --lands 1-20 [--out result.json] [--work 3]"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import farming as fm  # noqa: E402

SIDE, THINK = 420, 0.5
WAYS = ("round", "nearest", "straight", "wander")


class Land:
    def __init__(self, seed):
        r = self.r = np.random.default_rng(seed)
        self.rocks = np.c_[r.uniform(0, SIDE, (38, 2)), r.uniform(8, 22, 38)]
        self.drops = [
            (p, p + r.uniform(25, 60) * np.array([math.cos(a), math.sin(a)]))
            for p, a in zip(r.uniform(20, SIDE - 20, (10, 2)), r.uniform(0, 6.28, 10))
        ]
        self.things = np.array(
            [p for p in r.uniform(10, SIDE - 10, (90, 2)) if self.free(p)]
        )
        while not self.free(p := r.uniform(150, 270, 2)):
            pass
        self.begin = p

    def free(self, p) -> bool:
        return bool(
            (np.linalg.norm(self.rocks[:, :2] - p, axis=1) > self.rocks[:, 2]).all()
            and (p > 0).all()
            and (p < SIDE).all()
        )

    def step(self, a, b):
        """From a towards b: over a drop only downwards, never through a rock."""
        if not self.free(b):
            return None
        for p, q in self.drops:
            u, v = q - p, b - a
            den = u[0] * v[1] - u[1] * v[0]
            if abs(den) < 1e-9:
                continue
            w = a - p
            s, t = (w[0] * v[1] - w[1] * v[0]) / den, (w[0] * u[1] - w[1] * u[0]) / den
            if 0 <= s <= 1 and 0 <= t <= 1 and den > 0:
                return None
        return b

    def move(self, pos, way):
        """One think step; at a rock she slides along it a little."""
        for off in (0, 0.7, -0.7):
            w = way + off + self.r.normal(0, 0.12)
            q = self.step(
                pos, pos + fm.SPEED * THINK * np.array([math.cos(w), math.sin(w)])
            )
            if q is not None:
                return q
        return pos


def wander(land, pos, seconds, take=None):
    out, way, t = [pos], land.r.uniform(0, 6.28), 0.0
    while t < seconds:
        q = land.move(pos, way)
        way += land.r.normal(0, 0.1) if q is not pos else land.r.uniform(1, 5)
        pos, t = q, t + THINK
        out.append(pos)
        if take is not None and take(pos):
            t += fm.PICK_S
    return out


def land_run(args) -> dict:
    seed, way = args
    land = Land(seed)
    trail, starts = [], []
    for k in range(3):  # three runs of 12 minutes, each from somewhere she has been
        starts.append(len(trail))
        at = land.begin if not k else trail[land.r.integers(len(trail))]
        trail += wander(land, at, 720)
    T = np.array(trail)
    spots = []
    for n, p in enumerate(land.things):
        d = np.linalg.norm(T - p, axis=1)
        if (
            d.min() < 4
        ):  # she stood there when she saw it; its place on the map is a little off
            spots.append(
                {
                    "item": str(n),
                    "pos": (T[d.argmin()] + land.r.normal(0, 1, 2)).tolist(),
                }
            )
    there = {
        s["item"] for s in spots if land.r.random() < 0.85
    }  # some are gone, nobody told her
    here = T[land.r.integers(len(T))]
    left, got, times = {int(n) for n in there}, 0, []
    land.r = np.random.default_rng(seed + 10**6)
    off = [0.0]

    def take(pos):
        nonlocal got
        for n in list(left):
            if np.linalg.norm(land.things[n] - pos) < 5:
                left.discard(n)
                got += 1
                times.append(now)
                return True
        return False

    pos, now, plan = here.copy(), 0.0, {"ok": True}
    f = fm.Farm(trail, starts, spots)
    if way == "wander":
        for q in wander(land, pos, 300, take):
            pos = q
        return {"land": seed, "way": way, "got": got, "known": len(spots)}
    if way == "nearest":
        fm.best_round = lambda d, budget, stop: [
            min(range(1, len(d)), key=lambda k: d[0][k])
        ]
    plan = f.start(0.0, pos) if way != "nearest" else f._plan(0.0, pos)
    f.end = 300.0
    todo = [np.array(s["pos"]) for s in spots]
    stuck, seen_at = 0, None
    while now < 300 and plan["ok"]:
        if way == "straight":
            if not todo:
                break
            k = min(range(len(todo)), key=lambda i: np.linalg.norm(todo[i] - pos))
            goal = todo[k]
            if np.linalg.norm(goal - pos) < 3 or stuck > 24:
                todo.pop(k)
                stuck = 0
                continue
        else:
            goal = f.next_target(now, pos)
            if goal is None:
                if way == "nearest" and f._plan(now, pos)["ok"]:
                    continue
                break
        q = (
            land.move(pos, math.atan2(goal[1] - pos[1], goal[0] - pos[0]))
            if np.linalg.norm(goal - pos) > 1
            else pos
        )
        stuck = stuck + 1 if np.linalg.norm(q - pos) < 0.3 else 0
        pos, now = q, now + THINK
        off.append(float(np.linalg.norm(T - pos, axis=1).min()))
        if take(pos):
            now += fm.PICK_S
            if (
                way != "straight"
                and f.goal is not None
                and np.linalg.norm(np.array(f.goal["pos"]) - pos) < 8
            ):
                f.arrived()
        elif way != "straight" and f.at_goal:
            seen_at = now if seen_at is None else seen_at
            if now - seen_at > 3:  # nothing there
                f.arrived()
                seen_at = None
        else:
            seen_at = None
    return {"land": seed, "way": way, "got": got, "known": len(spots), "off": round(max(off), 1), "promised": plan.get("items"), "ok": plan["ok"], "failed": len(f.lost)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lands", required=True)
    ap.add_argument("--work", type=int, default=3)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit("played already")
    lo, hi = map(int, a.lands.split("-"))
    jobs = [(s, w) for s in range(lo, hi + 1) for w in WAYS]
    with ProcessPoolExecutor(a.work, max_tasks_per_child=1) as pool:
        rows = list(pool.map(land_run, jobs))
    by = {w: [r for r in rows if r["way"] == w] for w in WAYS}
    out = {
        "lands": a.lands,
        "got": {
            w: round(float(np.mean([r["got"] for r in v])), 2) for w, v in by.items()
        },
    }
    p = by["round"]
    gain = np.array([r["got"] for r in p]) - np.array([r["got"] for r in by["nearest"]])
    boot = np.random.default_rng(0).choice(gain, (4000, len(gain))).mean(1)
    out |= {"known": round(float(np.mean([r["known"] for r in p])), 1), "no_round": sum(not r["ok"] for r in p), "more_than_nearest": [round(float(v), 2) for v in (gain.mean(), *np.quantile(boot, (0.025, 0.975)))],
            "farthest_off_known_ground": max(r["off"] for r in p), "share_of_the_promise": round(sum(r["got"] for r in p) / sum(r["promised"] or 0 for r in p), 2),
            "failed_ways": round(float(np.mean([r["failed"] for r in p])), 2)}  # fmt: skip
    rules = {"more than nearest, 95 % range above 0": out["more_than_nearest"][1] > 0, "not fewer than straight": out["got"]["round"] >= out["got"]["straight"],
             "at most 15 px from known ground": out["farthest_off_known_ground"] <= 15, "at least 0.8 of the promise": out["share_of_the_promise"] >= 0.8}  # fmt: skip
    out |= {"rules": rules, "PASS": all(rules.values())}
    print(json.dumps(out))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(
            json.dumps({"sum": out, "rows": rows}, indent=0) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
