"""Where do our attacks end? Counts shots, goals, lost balls and possession on practice seeds.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/look.py --level easy --seeds 21-28
"""

from __future__ import annotations

import argparse
import importlib
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def one(job):
    module, level, seed = job
    import duel
    import gfootball.env as fe

    ctrl = importlib.import_module(module)
    env = fe.create_environment(env_name=duel.LEVELS[level], representation="raw", render=False,
                                other_config_options={"game_engine_random_seed": seed})  # fmt: skip
    obs, done, c, last_owner, where = env.reset(), False, Counter(), -1, (0, 0)
    names = {9: "long", 10: "high", 11: "short", 12: "shot"}
    kick, kick_t, step, score = None, -99, 0, [0, 0]
    while not done:
        o = obs[0]
        own = o["ball_owned_team"]
        c[f"own{own}"] += 1
        c[f"mode{o['game_mode']}"] += 1
        if own == 0:
            where = tuple(round(v, 1) for v in o["ball"][:2])
        if own != -1 and own != last_owner:
            if last_owner == 0:
                how = kick if step - kick_t < 40 else "run"
                c[f"lost by {how} x{where[0]:+.1f}"[:22]] += 1
                c[f"LOST {how}"] += 1
            last_owner = own
        elif own == 0 and kick and step - kick_t > 5:
            c[f"OK {kick}"] += 1
            kick = None
        a = ctrl.act(o)
        if a in names and own == 0:
            if step - kick_t > 5:
                c[f"kick {names[a]}"] += 1
                if a == 12:
                    c[f"shot from x{o['ball'][0]:.1f} y{abs(o['ball'][1]):.1f}"] += 1
            kick, kick_t = names[a], step
        obs, _r, done, _i = env.step([a])
        step += 1
        if obs[0]["score"] != score:
            c[
                "GOAL "
                + ("ours" if obs[0]["score"][0] > score[0] else "theirs")
                + f" after {kick if step - kick_t < 40 else 'run'}"
            ] += 1
            score = list(obs[0]["score"])
    env.close()
    return c


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="agent_v6")
    ap.add_argument("--level", default="easy")
    ap.add_argument("--seeds", default="21-28")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split("-"))
    total = Counter()
    with Pool(4) as pool:
        for c in pool.imap_unordered(
            one, [(a.agent, a.level, s) for s in range(lo, hi + 1)]
        ):
            total += c
    for k, v in sorted(total.items()):
        print(f"{k:28s} {v / (hi - lo + 1):.1f}")
