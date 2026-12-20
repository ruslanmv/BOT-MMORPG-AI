"""Hungry Geese games on Kaggle's official local engine: our bot + 3 copies of one
opponent, our bot in each seat once per seed. One JSON line per game.

    .dev-data/sims/venv-kaggle/bin/python devtools/geese/duel.py \
        --a survivor --b greedy --seeds 1-25 --out runs.jsonl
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
    if name in ("random", "greedy"):
        return name
    sys.path.insert(0, str(HERE))
    import bots

    return getattr(bots, name)


def play(a: str, b: str, seed: int, seat: int) -> dict:
    from kaggle_environments import make

    random.seed(seed * 4 + seat)
    env = make("hungry_geese", configuration={"randomSeed": seed}, debug=False)
    agents = [agent_of(b)] * 4
    agents[seat] = agent_of(a)
    t = time.time()
    steps = env.run(agents)
    rewards = [s.reward or 0 for s in steps[-1]]
    mine = rewards[seat]
    best_other = max(r for i, r in enumerate(rewards) if i != seat)
    return {
        "seed": seed,
        "a": a,
        "b": b,
        "seat": seat,
        "rewards": rewards,
        "a_won": mine > best_other,
        "rank": 1 + sum(1 for i, r in enumerate(rewards) if i != seat and r > mine),
        "steps": len(steps) - 1,
        "seconds": round(time.time() - t, 2),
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
            for seat in range(4):
                row = play(o.a, o.b, s, seat)
                f.write(json.dumps(row) + "\n")
                f.flush()
                games += 1
                wins += row["a_won"]
    print(json.dumps({"a": o.a, "b": o.b, "games": games, "a_wins": wins}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
