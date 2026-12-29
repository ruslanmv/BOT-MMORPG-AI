"""Improve the Tank Commander's numbers by playing practice matches (dev only).

An evolution search: every round tries several sets of numbers, plays each on the same practice seeds, keeps the best
and tries small changes around them. The best sets are played again on new seeds every round, so luck is not kept.

    python devtools/bar_commander/train.py --home <folder> --out <folder> --against BARb:medium --rounds 6

Practice uses seeds 1000 and up only. The final test (docs/bar-commander-task.md) uses other seeds, never seen here.
Progress is saved after every match in <out>/matches.jsonl, so a stopped run continues where it was.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from play import DEFAULTS, play

# number -> (lowest, highest, search on a log scale)
SPACE = {
    "energy": (5, 13, False), "energy_low": (0.15, 0.7, False), "com_reach": (500, 2500, False), "com_fear": (80, 900, True),
    "metal_per_factory": (6, 22, True), "bank": (150, 800, True), "com_help": (0, 8, False),
    "start_energy": (50, 130, False), "start_mines": (2, 4, False),
    "early_mines": (4, 16, False), "first_workers": (1, 5, False), "nanos": (0, 3, False), "turrets": (0, 1.2, False), "workers": (2, 6, False),
    "workers_per_mine": (0.1, 0.8, True), "tanks_per_worker": (0.4, 4, True), "light": (0, 1, False),
    "main": (0, 1, False), "siege": (0, 1, False), "rally": (300, 1800, False), "wave": (900, 7000, True),
    "wave_growth": (0, 1, False), "wave_max": (4000, 20000, True), "retreat": (0.6, 2.5, True),
    "revenge": (0.8, 2.2, False), "guard": (300, 1100, False),
    "answer": (1, 4, True), "answer_range": (1000, 5000, True), "repair": (0, 0.6, False), "raiders": (0, 8, False),
    "base_guns": (0, 6, False), "com_energy": (60, 220, False), "air": (0, 16, False),
    "air_minute": (2.5, 9, False), "air_energy": (50, 500, True), "air_help": (0, 6, False), "air_crew": (0, 7, False), "air_park": (300, 1500, True), "energy_push": (0, 400, False), "air_patience": (15, 200, True), "hold": (500, 5000, True), "raid_minute": (3, 15, False), "scavenge": (300, 3000, True), "hunt": (0, 3000, False), "near": (0.05, 1, True),
}  # fmt: skip
HAND = [  # first guesses
    {},
    {"wave": 4000, "turrets": 0.7},
    {"wave": 3000, "turrets": 0.4, "light": 0.7, "main": 0.3, "siege": 0.0},
    {"wave": 5500, "turrets": 1.0, "main": 0.8, "light": 0.1, "rally": 500},
]


def key(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:10]


def mix(params: dict) -> dict:
    return {k: round(float(params.get(k, DEFAULTS[k])), 4) for k in SPACE}


def mutate(params: dict, size: float, rng: random.Random) -> dict:
    out = {}
    for k, (lo, hi, log) in SPACE.items():
        v = params[k]
        if rng.random() < 0.5:
            if log:
                v = math.exp(
                    math.log(max(v, 1e-6)) + rng.gauss(0, size) * math.log(hi / lo)
                )
            else:
                v += rng.gauss(0, size) * (hi - lo)
        out[k] = round(min(hi, max(lo, v)), 4)
    if out["light"] + out["main"] + out["siege"] < 0.05:
        out["main"] = 0.5
    return out


def cross(a: dict, b: dict, rng: random.Random) -> dict:
    return {k: (a if rng.random() < 0.5 else b)[k] for k in SPACE}


def fitness(row: dict, minutes: float) -> float | None:
    """A win is worth 1 to 1.5 (quicker is better); anything else below 0.8: surviving and fair fights count."""
    if row.get("error"):
        return None
    if row["won"]:
        return 1.5 - 0.5 * row["minutes"] / minutes
    trade = row.get("dealt", 0) / max(1, row.get("dealt", 0) + row.get("taken", 0))
    return 0.35 * min(1, row["minutes"] / minutes) + 0.45 * trade


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--home", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--against", default="BARb:medium")
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--size", type=int, default=9, help="sets of numbers per round")
    ap.add_argument("--games", type=int, default=2, help="matches per set and round")
    ap.add_argument("--minutes", type=float, default=25)
    ap.add_argument("--wall", type=float, default=400)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument(
        "--start",
        type=Path,
        nargs="*",
        default=[],
        help="extra sets of numbers to begin with",
    )
    ap.add_argument("--map", default="Red Comet Remake 1.8")
    ap.add_argument("--game", default="Beyond All Reason test-32347-d46b6e9")
    ap.add_argument("--seed0", type=int, default=1000)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    log = a.out / "matches.jsonl"
    done, sets = {}, {}
    for line in log.read_text().splitlines() if log.exists() else []:
        r = json.loads(line)
        done[(r["set"], r["seed"], r["against"])] = r
        sets[r["set"]] = r["params"]
    rng = random.Random(a.seed0)
    people = [mix(json.loads(p.read_text())) for p in a.start] + [mix(h) for h in HAND]
    while len(people) < a.size:
        people.append(mutate(rng.choice(people[: len(HAND) + len(a.start)]), 0.15, rng))

    def score(params: dict) -> tuple[float, int]:
        got = [
            fitness(r, a.minutes)
            for (k, _, o), r in done.items()
            if k == key(params) and o == a.against
        ]
        got = [g for g in got if g is not None]
        return (sum(got) - 0.0) / (len(got) + 0.6) if got else 0.0, len(
            got
        )  # few matches count a little less

    for n in range(a.rounds):
        jobs = [(p, a.seed0 + n * a.games + g) for g in range(a.games) for p in people]
        jobs = [(p, s) for p, s in jobs if (key(p), s, a.against) not in done]

        def run(job):
            i, (p, s) = job
            return p, play(a.home.resolve(), a.against, s, p, map_name=a.map, game=a.game, minutes=a.minutes,
                           wall=a.wall, port=21000 + i, log_dir=a.out / "logs" / key(p))  # fmt: skip

        with ThreadPoolExecutor(a.parallel) as pool:
            for p, r in pool.map(run, enumerate(jobs)):
                r.update(set=key(p), params=p, round=n)
                done[(key(p), r["seed"], a.against)] = r
                sets[key(p)] = p
                with open(log, "a") as f:
                    f.write(json.dumps(r) + "\n")
        ranked = sorted(sets.values(), key=score, reverse=True)
        for p in ranked[:3]:
            wins = sum(
                bool(r.get("won"))
                for (k, _, o), r in done.items()
                if k == key(p) and o == a.against
            )
            print(
                f"round {n + 1}: set {key(p)} score {score(p)[0]:.2f} wins {wins} of {score(p)[1]}",
                flush=True,
            )
        (a.out / "best.json").write_text(json.dumps(ranked[0], indent=1))
        size = 0.16 * 0.85**n
        people = ranked[:3]
        while len(people) < a.size:
            child = (
                cross(rng.choice(ranked[:4]), rng.choice(ranked[:4]), rng)
                if rng.random() < 0.5
                else rng.choice(ranked[:3])
            )
            people.append(mutate(child, size, rng))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
