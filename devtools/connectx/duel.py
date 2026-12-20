"""ConnectX duel on Kaggle's official local engine.

Every seed starts with 2 random opening moves (one per player, from the seed), then
the bots play; each seed is played twice with the sides swapped. One JSON line per game.

    .dev-data/sims/venv-kaggle/bin/python devtools/connectx/duel.py \
        --a searcher --b negamax --seeds 1-30 --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPENING_PLIES = 2


def seeds_of(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def base_agent(name: str):
    from kaggle_environments import make

    if name in ("random", "negamax"):
        return make("connectx").agents[name]
    sys.path.insert(0, str(HERE))
    import bots

    return getattr(bots, name)


def with_opening(agent, opening: list[int]):
    """Play the seed's opening moves first, then hand over to the bot."""

    def act(obs, config):
        ply = sum(1 for v in obs.board if v)
        if ply < len(opening):
            return opening[ply]
        return agent(obs, config)

    return act


def play(a: str, b: str, seed: int, a_first: bool) -> dict:
    from kaggle_environments import make

    rng = random.Random(seed)
    opening = [rng.randrange(7) for _ in range(OPENING_PLIES)]
    random.seed(seed * 2 + (0 if a_first else 1))
    env = make("connectx", debug=False)
    pa, pb = with_opening(base_agent(a), opening), with_opening(base_agent(b), opening)
    t = time.time()
    steps = env.run([pa, pb] if a_first else [pb, pa])
    r = [s.reward for s in steps[-1]]
    ra, rb = (r[0], r[1]) if a_first else (r[1], r[0])
    return {
        "seed": seed,
        "a": a,
        "b": b,
        "a_first": a_first,
        "opening": opening,
        "reward_a": ra,
        "reward_b": rb,
        "a_won": (ra or 0) > (rb or 0),
        "draw": ra == rb,
        "plies": len(steps) - 1,
        "status": [s.status for s in steps[-1]],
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
    wins = games = draws = 0
    with out.open("w") as f:
        for s in seeds_of(o.seeds):
            for first in (True, False):
                row = play(o.a, o.b, s, first)
                f.write(json.dumps(row) + "\n")
                f.flush()
                games += 1
                wins += row["a_won"]
                draws += row["draw"]
    print(
        json.dumps({"a": o.a, "b": o.b, "games": games, "a_wins": wins, "draws": draws})
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
