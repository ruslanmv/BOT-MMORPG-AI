"""Kore Fleets duel on Kaggle's official local engine.

Each seed is played twice with the sides swapped; one JSON line per game.

    .dev-data/sims/venv-kaggle/bin/python devtools/kore/duel.py \
        --a planner --b balanced --seeds 1-30 --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def seeds_of(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def agent_of(name: str):
    """Built-in names stay strings (the engine runs them); ours are functions."""
    if name in ("random", "miner", "do_nothing", "balanced", "attacker"):
        return name
    sys.path.insert(0, str(HERE))
    import bots

    return getattr(bots, name)


def play(a: str, b: str, seed: int, a_first: bool) -> dict:
    from kaggle_environments import make

    random.seed(seed * 2 + (0 if a_first else 1))
    env = make("kore_fleets", configuration={"randomSeed": seed}, debug=False)
    agents = [agent_of(a), agent_of(b)] if a_first else [agent_of(b), agent_of(a)]
    t = time.time()
    steps = env.run(agents)
    r = [s.reward if s.reward is not None else -1 for s in steps[-1]]
    ra, rb = (r[0], r[1]) if a_first else (r[1], r[0])
    status = [s.status for s in steps[-1]]
    return {
        "seed": seed,
        "a": a,
        "b": b,
        "a_first": a_first,
        "reward_a": ra,
        "reward_b": rb,
        "a_won": ra > rb,
        "steps": len(steps),
        "status": status,
        "seconds": round(time.time() - t, 1),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    o = ap.parse_args(argv)
    out = Path(o.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    wins = games = 0
    with out.open("w") as f:
        for s in seeds_of(o.seeds):
            for first in (True, False):
                row = play(o.a, o.b, s, first)
                f.write(json.dumps(row) + "\n")
                f.flush()
                games += 1
                wins += row["a_won"]
    print(json.dumps({"a": o.a, "b": o.b, "games": games, "a_wins": wins}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
