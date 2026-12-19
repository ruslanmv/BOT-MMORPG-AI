"""Play Lux AI S3 games between two bots with the official engine (docs/luxai-s3-task.md).

    .dev-data/sims/venv-lux/bin/python devtools/lux/duel.py --a planner --b seeker --seeds 1-50 \
        [--out results.jsonl]

Each seed is played twice with the sides swapped. A game is won by winning more of its 5 matches.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS  # noqa: E402


def seeds_of(spec: str) -> list[int]:
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def play(env, bot0, bot1, seed: int) -> dict:
    obs, info = env.reset(seed=seed)
    bots = [bot0, bot1]
    step = 0
    while True:
        act = {f"player_{i}": bots[i].act(obs[f"player_{i}"], step) for i in range(2)}
        obs, _r, term, trunc, _ = env.step(act)
        step += 1
        if (
            bool(np.all(term["player_0"]))
            or bool(np.all(trunc["player_0"]))
            or step >= 505
        ):
            break
    wins = [int(v) for v in obs["player_0"]["team_wins"]]
    return {"wins": wins, "steps": step}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--a", required=True, choices=sorted(BOTS))
    p.add_argument("--b", required=True, choices=sorted(BOTS))
    p.add_argument("--seeds", required=True)
    p.add_argument("--out")
    args = p.parse_args()
    from luxai_s3.wrappers import LuxAIS3GymEnv

    env = LuxAIS3GymEnv(numpy_output=True)
    won = games = 0
    out = open(args.out, "a") if args.out else None
    for seed in seeds_of(args.seeds):
        for a_side in (0, 1):
            bots = [None, None]
            bots[a_side] = BOTS[args.a](a_side, seed)
            bots[1 - a_side] = BOTS[args.b](1 - a_side, seed + 7)
            r = play(env, bots[0], bots[1], seed)
            a_won = r["wins"][a_side] > r["wins"][1 - a_side]
            won += a_won
            games += 1
            row = {"seed": seed, "a": args.a, "b": args.b, "a_side": a_side,
                   "wins": r["wins"], "a_won": a_won}  # fmt: skip
            if out:
                out.write(json.dumps(row) + "\n")
                out.flush()
    print(json.dumps({"a": args.a, "b": args.b, "games": games, "a_wins": won,
                      "a_win_rate": round(won / max(games, 1), 3)}))  # fmt: skip


if __name__ == "__main__":
    main()
