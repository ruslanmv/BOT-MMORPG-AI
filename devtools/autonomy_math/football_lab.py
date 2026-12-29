"""Two measurements behind docs/autonomy-math.md, in Google Research Football (practice seeds 601 and up, never final seeds).

    python football_lab.py plan  --level medium --seeds 601-604 --mode base|fair|oracle --out plan.jsonl
    python football_lab.py nudge --level easy --seeds 621-624 --out nudge.jsonl

plan: our hand-written player v6 as it is (base), or with a planner on top. Every `--every` steps the planner saves the exact
game state, tries five variants of v6 for `--every` steps, goes on with plain v6 up to `--horizon` steps, and keeps the best.
  fair   = every trial gets new dice (the engine's random numbers), so the planner cannot know future luck
  oracle = trials use the game's real dice: an upper bound, not a player
nudge: 6 s before a goal of v6, half a second goes in a wrong direction. Then either the recorded keys are replayed blindly, or v6 looks
and decides again. How often does the goal still happen, and how fast do the two worlds drift apart?
Needs the engine of BOT's devtools/gfootball/setup.sh, with new_dice.patch applied (fair mode), and agent_v6.py (--players).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import random
import sys
import time

LEVELS = {"easy": "11_vs_11_easy_stochastic", "medium": "11_vs_11_stochastic", "hard": "11_vs_11_hard_stochastic"}
WITH_BALL = [{}, {"danger": 0.0}, {"danger": 2.0}, {"shot_d": 0.5, "shot_y": 0.3}, {"pass_bias": 0.5}]
WITHOUT = [{}, {"lead": 0.0}, {"lead": 14.0}, {"goal_side": 0.05}, {"slide_d": 0.03}]


def use_engine(path: str | None) -> None:
    if path:
        name = "gfootball_engine._gameplayfootball"
        spec = importlib.util.spec_from_file_location(name, path)
        sys.modules["_gameplayfootball"] = sys.modules[name] = m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)


def make(level: str, seed: int):
    import gfootball.env as fe

    return fe.create_environment(env_name=LEVELS[level], representation="raw", render=False,
                                 other_config_options={"game_engine_random_seed": seed})  # fmt: skip


class Player:
    """v6 with changeable numbers."""

    def __init__(self) -> None:
        import agent_v6

        self.v6, self.start = agent_v6, dict(agent_v6.P)

    def act(self, obs: dict, change: dict | None = None) -> int:
        self.v6.P.update(self.start)
        if change:
            self.v6.P.update(change)
        return self.v6.act(obs)


def value(obs: dict, before: list) -> float:
    """How good the end of a trial is: goals count most, then who has the ball and where."""
    goals = (obs["score"][0] - before[0]) - (obs["score"][1] - before[1])
    own = {0: 0.5, 1: -0.5}.get(obs["ball_owned_team"], 0.0)
    return 10 * goals + own + obs["ball"][0]


def trial(sim, state, player: Player, change: dict, every: int, horizon: int, dice: str) -> float:
    os.environ["GFB_NEW_DICE"] = dice
    sim.set_state(state)
    os.environ["GFB_NEW_DICE"] = ""
    obs = sim.observation()[0]
    before = list(obs["score"])
    for t in range(horizon):
        obs, _r, done, _i = sim.step([player.act(obs, change if t < every else None)])
        obs = obs[0]
        if done or list(obs["score"]) != before:
            return value(obs, before) * 0.995**t
    return value(obs, before)


def plan(a, seed: int) -> dict:
    env, player, t0, rng = make(a.level, seed), Player(), time.time(), random.Random(seed)
    obs, done, n, change, changed = env.reset(), False, 0, None, 0
    if a.mode != "base":
        sim = make(a.level, seed)
        sim.reset()
    while not done:
        if a.mode != "base" and n % a.every == 0:
            state, options = env.get_state(), WITH_BALL if obs[0]["ball_owned_team"] == 0 else WITHOUT
            dice = [str(rng.randrange(1, 2**31)) for _ in range(a.dice)] if a.mode == "fair" else [""]
            v = [sum(trial(sim, state, player, c, a.every, a.horizon, d) for d in dice) / len(dice) for c in options]
            best = max(range(len(v)), key=v.__getitem__)
            change = options[best] if v[best] > v[0] + 0.05 else None
            changed += change is not None
        obs, _r, done, _i = env.step([player.act(obs[0], change)])
        n += 1
    s = [int(x) for x in obs[0]["score"]]
    return {"mode": a.mode, "level": a.level, "seed": seed, "ours": s[0], "theirs": s[1], "every": a.every, "horizon": a.horizon,
            "dice": a.dice if a.mode == "fair" else 0, "changed": changed, "seconds": round(time.time() - t0)}  # fmt: skip


def metres(p: dict, q: dict) -> float:
    return math.hypot((p["ball"][0] - q["ball"][0]) * 54, (p["ball"][1] - q["ball"][1]) * 83)


def nudge(a, seed: int) -> list:
    env, player, states, acts, balls, out = make(a.level, seed), Player(), [], [], [], []
    obs, done = env.reset(), False
    lead, after = 60, 40
    while not done:
        states.append(env.get_state() if len(states) % 10 == 0 else None)
        acts.append(player.act(obs[0]))
        balls.append({"ball": list(obs[0]["ball"]), "score": list(obs[0]["score"]), "mode": obs[0]["game_mode"]})
        obs, _r, done, _i = env.step([acts[-1]])
    goals = [n for n in range(1, len(balls)) if balls[n]["score"][0] > balls[n - 1]["score"][0]]
    rng = random.Random(seed)
    for g in goals:
        s = (g - lead) // 10 * 10
        if s < 0 or any(balls[k]["mode"] for k in range(s, g)):
            continue
        other = rng.choice([x for x in range(1, 9) if x != acts[s]])
        for how in ("same", "replay", "look"):
            env.set_state(states[s])
            o, drift, hit = env.observation()[0], {}, None
            for k in range(g - s + after):
                n = s + k
                if n >= len(acts):
                    break
                act = acts[n] if how != "look" else player.act(o)
                if k < a.push and how != "same":
                    act = other
                o, _r, d, _i = env.step([act])
                o = o[0]
                if k + 1 in (1, 5, 10, 20, 30, 40, 50) and n + 1 < g:
                    drift[k + 1] = round(metres(o, balls[n + 1]), 4)
                if hit is None and o["score"][0] > balls[s]["score"][0]:
                    hit = k + 1
                if d:
                    break
            out.append({"level": a.level, "seed": seed, "goal_step": g, "from": s, "how": how, "goal_after": hit, "drift_m": drift})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["plan", "nudge"])
    ap.add_argument("--level", choices=list(LEVELS), required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--mode", choices=["base", "fair", "oracle"], default="base")
    ap.add_argument("--every", type=int, default=10)
    ap.add_argument("--horizon", type=int, default=60)
    ap.add_argument("--dice", type=int, default=2)
    ap.add_argument("--push", type=int, default=5, help="nudge: steps with a wrong direction")
    ap.add_argument("--players", required=True, help="folder with agent.py and agent_v6.py")
    ap.add_argument("--engine", help="engine built with new_dice.patch")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split("-"))
    if lo < 601 or hi > 4000:
        raise SystemExit("practice seeds 601-4000 only")
    sys.path.insert(0, a.players)
    use_engine(a.engine)
    for seed in range(lo, hi + 1):
        rows = [plan(a, seed)] if a.what == "plan" else nudge(a, seed)
        with open(a.out, "a") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        print(rows[0] if a.what == "plan" and rows else len(rows), flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
