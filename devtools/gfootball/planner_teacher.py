"""Lessons from the planner teacher (docs/gfootball-planner-net-task.md): v6 + planner plays, or the network plays and
the planner says what it would do (DAgger). Every step: the 125 numbers the network sees + the teacher's action.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/planner_teacher.py --levels medium,hard --seeds 20000-20003 \
    --engine .dev-data/sims/gfb-dice/_gameplayfootball.so --data .dev-data/gfb-planner/lessons [--net v1.pt]
About 14 minutes of one core per match; 4 matches at once.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
TRAIN = range(20000, 30000)
EVERY, HORIZON, DICE = (
    15,
    60,
    2,
)  # the Studio's measured setting: decide every 1.5 s, look 6 s ahead, two dice
_ENGINE = None


def _init(engine: str) -> None:
    global _ENGINE
    import football_lab

    football_lab.use_engine(engine)
    _ENGINE = engine


def decide(env, sim, player, obs, rng):
    """The planner's choice of v6 numbers at this moment (None = plain v6)."""
    import football_lab as fl

    state = env.get_state()
    options = fl.WITH_BALL if obs["ball_owned_team"] == 0 else fl.WITHOUT
    dice = [str(rng.randrange(1, 2**31)) for _ in range(DICE)]
    v = [
        sum(fl.trial(sim, state, player, c, EVERY, HORIZON, d) for d in dice) / DICE
        for c in options
    ]
    best = max(range(len(v)), key=v.__getitem__)
    return options[best] if v[best] > v[0] + 0.05 else None


def lesson(job):
    level, seed, net, out = job
    import football_lab as fl
    import neural

    me = neural.NeuralAgent(net) if net else None
    env, sim, player, rng, t0 = (
        fl.make(level, seed),
        fl.make(level, seed),
        fl.Player(),
        random.Random(seed),
        time.time(),
    )
    sim.reset()
    obs, done, n, change, X, Y = env.reset(), False, 0, None, [], []
    while not done:
        o = obs[0]
        if n % EVERY == 0:
            change = decide(env, sim, player, o, rng)
        teach = player.act(o, change)
        X.append(neural.features(o))
        Y.append(teach)
        obs, _r, done, _i = env.step([me.act(o) if me else teach])
        n += 1
    s = [int(v) for v in obs[0]["score"]]
    tag = f"{'dagger' if net else 'teacher'}-{level}-{seed}"
    np.savez_compressed(
        Path(out) / f"{tag}.npz", x=np.stack(X), y=np.asarray(Y, dtype=np.int64)
    )
    env.close()
    sim.close()
    return {"who": "network" if net else "teacher", "level": level, "seed": seed, "ours": s[0], "theirs": s[1],
            "steps": n, "minutes": round((time.time() - t0) / 60, 1)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="medium,hard")
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--engine", required=True)
    ap.add_argument("--data", default=".dev-data/gfb-planner/lessons")
    ap.add_argument("--net", help="DAgger: the network plays, the planner labels")
    ap.add_argument("--log", default=".dev-data/gfb-planner/lessons.jsonl")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    lo, hi = (int(v) for v in a.seeds.split("-"))
    if lo not in TRAIN or hi not in TRAIN:
        raise SystemExit("training seeds are 20000-29999")
    Path(a.data).mkdir(parents=True, exist_ok=True)
    jobs = [
        (lv, s, a.net, a.data) for s in range(lo, hi + 1) for lv in a.levels.split(",")
    ]
    with Pool(
        a.jobs, initializer=_init, initargs=(a.engine,), maxtasksperchild=1
    ) as pool:
        for r in pool.imap_unordered(lesson, jobs):
            print(json.dumps(r), flush=True)
            with open(a.log, "a") as f:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
