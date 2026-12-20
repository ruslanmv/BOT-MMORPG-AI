"""Rock Paper Scissors games on Kaggle's official local engine: our bot against each
built-in opponent, every seed twice with the sides swapped. One JSON line per game.

    .dev-data/sims/venv-kaggle/bin/python devtools/rps/duel.py --a finder --seeds 1-5 --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPPONENTS = [
    "rock",
    "paper",
    "scissors",
    "copy_opponent",
    "reactionary",
    "counter_reactionary",
    "statistical",
]


def seeds_of(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def ours(name: str):
    sys.path.insert(0, str(HERE))
    import bots

    return getattr(bots, name)


def play(a: str, b: str, seed: int, a_first: bool) -> dict:
    from kaggle_environments import make

    random.seed(seed * 2 + (0 if a_first else 1))
    env = make("rps", debug=False)
    agents = [ours(a), b] if a_first else [b, ours(a)]
    t = time.time()
    steps = env.run(agents)
    r = [s.reward or 0 for s in steps[-1]]
    ra = r[0] if a_first else r[1]
    return {
        "seed": seed,
        "a": a,
        "b": b,
        "a_first": a_first,
        "reward_a": ra,
        "a_won": ra > 0,
        "seconds": round(time.time() - t, 1),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--a", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    o = ap.parse_args(argv)
    out = Path(o.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    wins: dict[str, int] = {}
    with out.open("w") as f:
        for b in OPPONENTS:
            for s in seeds_of(o.seeds):
                for first in (True, False):
                    row = play(o.a, b, s, first)
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    wins[b] = wins.get(b, 0) + row["a_won"]
    print(
        json.dumps(
            {
                "a": o.a,
                "wins_per_opponent": wins,
                "games_per_opponent": 2 * len(seeds_of(o.seeds)),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
