"""LunarLander (Gymnasium, free, MIT): land a small rocket on a pad, as a test world (development only).

Records the game picture with the true answer for each picture, read from the
game's own physics: where is the landing pad compared with the lander? ``pad_left``,
``pad_below`` or ``pad_right``. Positions near the pad's edges are left out
(``scene: null``) so the test is fair. The pilot mixes the game's own autopilot
with random thrusts, and each flight starts over a random spot of the sky.

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/lunar_run.py \
        frames --steps 4000 --seed 1 --out .dev-data/sims/runs/lunar1

Needs ``pip install gymnasium box2d`` (setup.sh lunar). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

MARGIN = 0.8  # world units (the pad is 4 wide): a gap around its edges
SKY_TOP, SKY_W = (
    12.3,
    20.0,
)  # the lander must be fully on screen (600x400 view = 20x13.3)


def pad_scene(x: float, x1: float, x2: float, y: float = 0.0) -> str | None:
    if y > SKY_TOP or not 0.7 < x < SKY_W - 0.7:  # off screen: nothing to see
        return None
    if x < x1 - MARGIN:
        return "pad_right"  # the pad is to the right of the lander
    if x > x2 + MARGIN:
        return "pad_left"
    if x1 + MARGIN <= x <= x2 - MARGIN:
        return "pad_below"
    return None


def start_somewhere(env, rnd: random.Random) -> None:
    """Start the flight over a random spot of the sky (lander and legs move together),
    so the pad is seen from both sides, not only from straight above."""
    u = env.unwrapped
    dx = rnd.uniform(1.5, SKY_W - 1.5) - float(u.lander.position[0])
    dy = -rnd.uniform(1.5, 4.0)  # a little lower, so it is on screen at once
    for body in [u.lander, *u.legs]:
        body.position = (body.position[0] + dx, body.position[1] + dy)


def run_frames(args) -> dict:
    import gymnasium as gym
    from gymnasium.envs.box2d.lunar_lander import heuristic
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = gym.make("LunarLander-v3", render_mode="rgb_array")
    obs, _ = env.reset(seed=args.seed)
    start_somewhere(env, rnd)
    t0, n, episode, counts = time.monotonic(), 0, 1, {}
    drift = rnd.choice([1, 3])  # side engine to drift with, this episode
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            r = rnd.random()
            if r < 0.25:
                action = drift  # wander sideways
            elif r < 0.45:
                action = rnd.randrange(4)
            else:
                action = int(heuristic(env.unwrapped, obs))
            obs, _r, term, trunc, _info = env.step(action)
            u = env.unwrapped
            if step % args.every == 0 and u.lander is not None:
                x, y = float(u.lander.position[0]), float(u.lander.position[1])
                scene = pad_scene(x, u.helipad_x1, u.helipad_x2, y)
                name = f"frame_{n:05d}.png"
                Image.fromarray(env.render()).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "scene": scene,
                    "x": round(x, 2),
                    "y": round(y, 2),
                }
                tf.write(json.dumps(row) + "\n")
                k = scene or "left_out"
                counts[k] = counts.get(k, 0) + 1
                n += 1
            if term or trunc:
                episode += 1
                drift = rnd.choice([1, 3])
                obs, _ = env.reset(seed=args.seed * 1000 + episode)
                start_somewhere(env, rnd)
    env.close()
    summary = {
        "simulator": "lunar",
        "frames": n,
        "steps": args.steps,
        "episodes": episode,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--steps", type=int, default=4000)
    p.add_argument("--every", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/lunar")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
