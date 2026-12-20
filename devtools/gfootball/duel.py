"""Play full matches: our controller (or a baseline) vs the built-in AI, one JSON line per match.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/duel.py --level easy --seeds 1-10 --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importlib  # noqa: E402

import agent  # noqa: E402

LEVELS = {
    "easy": "11_vs_11_easy_stochastic",
    "medium": "11_vs_11_stochastic",
    "hard": "11_vs_11_hard_stochastic",
}


def play(level: str, seed: int, who: str = "agent", ctrl=agent) -> dict:
    import gfootball.env as fe

    env = fe.create_environment(env_name=LEVELS[level], representation="raw", render=False,
                                other_config_options={"game_engine_random_seed": seed})  # fmt: skip
    obs = env.reset()
    rng = random.Random(seed)
    done, steps, t0 = False, 0, time.time()
    while not done:
        if who == "agent":
            a = ctrl.act(obs[0])
        elif who == "random":
            a = rng.randrange(19)
        else:
            a = agent.IDLE
        obs, _r, done, _info = env.step([a])
        steps += 1
    score = obs[0]["score"]
    env.close()
    return {"who": who, "level": level, "seed": seed, "ours": score[0], "theirs": score[1],
            "won": score[0] > score[1], "steps": steps, "seconds": round(time.time() - t0, 1)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", choices=list(LEVELS), required=True)
    ap.add_argument("--seeds", required=True, help="e.g. 1-10")
    ap.add_argument("--who", default="agent", choices=["agent", "random", "idle"])
    ap.add_argument(
        "--agent",
        default="agent",
        help="controller module in this folder, e.g. agent_v4",
    )
    ap.add_argument("--out")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split("-"))
    for s in range(lo, hi + 1):
        r = play(a.level, s, a.who, importlib.import_module(a.agent))
        r["agent"] = a.agent
        print(json.dumps(r), flush=True)
        if a.out:
            with open(a.out, "a") as f:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
