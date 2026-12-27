"""Practice: find better numbers for the Zero-K survivor (dev only). See docs/zerok-survivor-task.md.

    python -I train.py --engine DIR --data DIR --out DIR --hours 2 [--start numbers.json]

Tries changed copies of the best numbers. Every try plays 3 practice seeds; a promising one plays 5 more, the same seeds as the
best so far, and replaces it only if it survives longer on average over all 8. Two matches at a time (memory).
"""

import argparse
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from play import play

RANGES = {
    "cons": (3, 10),
    "mexes": (5, 20),
    "erate": (0.8, 2),
    "guard": (0, 0.6),
    "ring": (120, 600),
    "spread": (100, 450),
    "laser": (0.5, 5),
    "missile": (0.5, 4),
    "riot": (0.5, 5),
    "heavy": (0, 4),
    "flak": (0, 1),
    "gauss": (0, 3),
    "caretakers": (0, 10),
    "fusion_after": (6, 30),
    "first_gun": (0.5, 3),
    "gun_rate": (2, 8),
    "reach": (900, 3500),
    "eggs_below": (0, 300),
    "flee": (0, 700),
    "early_ring": (0.2, 1),
    "grow": (3, 25),
    "cons_early": (3, 7),
    "mexes_early": (3, 9),
    "riot_first": (0, 5),
    "brave": (1, 8),
    "mine_guns": (0, 3),
    "mine_guard": (2, 9),
    "squad": (0, 14),
    "squad_grow": (0, 1.5),
    "squad_from": (0.5, 5),
    "squad_max": (8, 40),
    "tough_from": (4, 16),
    "hunt": (1200, 4000),
    "power_base": (6, 24),
    "power_grow": (0.3, 3),
}
WHOLE = {
    "cons",
    "mexes",
    "caretakers",
    "cons_early",
    "mexes_early",
    "riot_first",
    "mine_guard",
}
SEEDS = list(range(1000, 1008))


def change(best):
    n = dict(best)
    for k in random.sample(sorted(RANGES), random.randint(1, 5)):
        a, b = RANGES[k]
        v = (
            n[k] + random.gauss(0, 0.22) * (b - a)
            if k in n and random.random() < 0.8
            else random.uniform(a, b)
        )
        n[k] = round(min(b, max(a, v)), None if k in WHOLE else 2)
    return n


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hours", type=float, default=1)
    p.add_argument("--start", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    end = time.time() + a.hours * 3600

    def minutes(numbers, seeds, tag):
        with ThreadPoolExecutor(2) as pool:
            rows = list(
                pool.map(
                    lambda s: play(
                        a.engine.resolve(),
                        a.data.resolve(),
                        "Normal",
                        s,
                        "ours",
                        numbers,
                        30,
                        a.out / "last",
                    ),
                    seeds,
                )
            )
        with open(a.out / "matches.jsonl", "a") as f:
            for r in rows:
                f.write(json.dumps({**r, "try": tag, "numbers": numbers}) + "\n")
        return [r["minutes"] or 0 for r in rows]

    def note(*x):
        with open(a.out / "log.txt", "a") as f:
            print(time.strftime("%H:%M"), *x, file=f)

    best = json.loads(a.start.read_text()) if a.start else {}
    score = minutes(best, SEEDS, 0)
    note("start", score, sum(score) / 8)
    i = 0
    while time.time() < end:
        i += 1
        n = change(best)
        got = minutes(n, SEEDS[:3], i)
        if sum(got) > sum(score[:3]):
            got += minutes(n, SEEDS[3:], i)
            if sum(got) > sum(score):
                best, score = n, got
                (a.out / "best.json").write_text(json.dumps(best, indent=1))
                note("better", i, score, round(sum(score) / 8, 1), json.dumps(best))
    note("done", i, "tries")


if __name__ == "__main__":
    main()
