"""Before training a tactic chooser: is the best v6 setting at a moment still best with NEW dice?

Plain v6 plays a practice match. At every 5th planner moment (every 75 steps) the five settings of the planner are each
tried with 8 dice (set A) and 8 other dice (set B) from the saved state (football_lab.trial). One JSON line per moment:
the 5 mean values on A and on B, ball owner, step. Then `summary` says:
  - gain of A's best over the default, measured on B (held-out dice); if about 0, the planner's edge was luck
  - the best single fixed setting (the "always the same tactic" baseline).

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/value_check.py run --levels medium,hard --seeds 20200-20203 \
    --engine .dev-data/sims/gfb-dice/_gameplayfootball.so --out .dev-data/gfb-planner/values.jsonl
python3 devtools/gfootball/value_check.py summary .dev-data/gfb-planner/values.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
EVERY, HORIZON, N_DICE, MOMENT_EVERY = 15, 60, 8, 75


def _init(engine):
    import football_lab

    football_lab.use_engine(engine)


def one(job):
    level, seed = job
    import football_lab as fl

    env, sim, player, rng = (
        fl.make(level, seed),
        fl.make(level, seed),
        fl.Player(),
        random.Random(seed * 7 + 1),
    )
    sim.reset()
    obs, done, n, rows = env.reset(), False, 0, []
    while not done:
        o = obs[0]
        if n % MOMENT_EVERY == 0 and o["game_mode"] == 0:
            state = env.get_state()
            mine = o["ball_owned_team"] == 0
            opts = fl.WITH_BALL if mine else fl.WITHOUT
            dice_a = [str(rng.randrange(1, 2**31)) for _ in range(N_DICE)]
            dice_b = [str(rng.randrange(1, 2**31)) for _ in range(N_DICE)]
            va = [
                statistics.mean(
                    fl.trial(sim, state, player, c, EVERY, HORIZON, d) for d in dice_a
                )
                for c in opts
            ]
            vb = [
                statistics.mean(
                    fl.trial(sim, state, player, c, EVERY, HORIZON, d) for d in dice_b
                )
                for c in opts
            ]
            rows.append(
                {
                    "level": level,
                    "seed": seed,
                    "step": n,
                    "with_ball": mine,
                    "a": va,
                    "b": vb,
                }
            )
        obs, _r, done, _i = env.step([player.act(o)])
        n += 1
    env.close()
    sim.close()
    return rows


def summary(path: str) -> dict:
    rows = [json.loads(x) for x in open(path) if x.strip()]
    out = {"moments": len(rows)}
    for name, sel in (("all", rows), ("with_ball", [r for r in rows if r["with_ball"]]),
                      ("without_ball", [r for r in rows if not r["with_ball"]])):  # fmt: skip
        if not sel:
            continue
        gain_a, gain_b, changed = [], [], 0
        for r in sel:
            best = max(range(5), key=lambda i: r["a"][i])
            gain_a.append(r["a"][best] - r["a"][0])
            gain_b.append(
                r["b"][best] - r["b"][0]
            )  # the same choice, judged with dice it never saw
            changed += best != 0
        fixed = [statistics.mean(r["b"][i] - r["b"][0] for r in sel) for i in range(5)]
        se = statistics.pstdev(gain_b) / max(1, len(gain_b)) ** 0.5
        out[name] = {"n": len(sel), "best_differs_from_default": changed,
                     "gain_on_A_mean": round(statistics.mean(gain_a), 3), "gain_on_B_mean": round(statistics.mean(gain_b), 3),
                     "gain_on_B_se": round(se, 3), "fixed_setting_gain_on_B": [round(x, 3) for x in fixed]}  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "summary"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("--levels", default="medium,hard")
    ap.add_argument("--seeds", default="20200-20203")
    ap.add_argument("--engine")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "summary":
        print(json.dumps(summary(a.path), indent=1))
        return
    lo, hi = (int(v) for v in a.seeds.split("-"))
    if not (20200 <= lo <= hi <= 20299):
        raise SystemExit("value-check seeds are 20200-20299")
    jobs = [(lv, s) for s in range(lo, hi + 1) for lv in a.levels.split(",")]
    with Pool(4, initializer=_init, initargs=(a.engine,), maxtasksperchild=1) as pool:
        for rows in pool.imap_unordered(one, jobs):
            with open(a.out, "a") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
            print(
                len(rows),
                rows[0]["level"] if rows else "",
                rows[0]["seed"] if rows else "",
                flush=True,
            )


if __name__ == "__main__":
    main()
