"""highway-env (free, MIT): top-down highway traffic as a test world (development only).

Records the top-down view with the true answer for each picture: which lane our
(green) car is in, how far the next car ahead is, and crashes. A simple driver
keeps changing lanes at random so every lane shows up.

    xvfb-run -a .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/highway_run.py \
        frames --steps 600 --out .dev-data/sims/runs/hw1

Needs ``pip install highway-env`` (setup.sh highway_env) and a screen (Xvfb):
the pygame renderer draws nothing with SDL's dummy video driver.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

LANES = 4
LANE_NAMES = ["lane_1", "lane_2", "lane_3", "lane_4"]  # top to bottom on screen


def make_env(seed: int):
    import gymnasium as gym
    import highway_env  # noqa: F401 -- registers the environments

    return gym.make(
        "highway-v0",
        render_mode="rgb_array",
        config={
            "lanes_count": LANES,
            "vehicles_count": 30,
            "duration": 60,
            "screen_width": 600,
            "screen_height": 150,
            "scaling": 5.5,
            "simulation_frequency": 10,
            "policy_frequency": 2,
        },
    )


def _ahead(env) -> float | None:
    me = env.unwrapped.vehicle
    lane = me.lane_index[2]
    best = None
    for v in env.unwrapped.road.vehicles:
        if v is me or v.lane_index[2] != lane:
            continue
        d = v.position[0] - me.position[0]
        if d > 0 and (best is None or d < best):
            best = d
    return best


def run_frames(args) -> dict:
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = make_env(args.seed)
    obs, info = env.reset(seed=args.seed)
    t0, n, episode, counts = time.monotonic(), 0, 1, {}
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            action = rnd.choices([0, 1, 2, 3, 4], weights=[2, 6, 2, 1, 1])[0]
            obs, _r, term, trunc, info = env.step(action)
            if step % args.every == 0:
                lane = int(env.unwrapped.vehicle.lane_index[2])
                ahead = _ahead(env)
                name = f"frame_{n:05d}.png"
                Image.fromarray(env.render()).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "scene": LANE_NAMES[lane],
                    "lane": lane,
                    "ahead_m": None if ahead is None else round(float(ahead), 1),
                    "speed": round(float(info.get("speed", 0.0)), 1),
                    "crash": bool(info.get("crashed", False)),
                }
                tf.write(json.dumps(row) + "\n")
                counts[row["scene"]] = counts.get(row["scene"], 0) + 1
                n += 1
            if term or trunc:
                episode += 1
                obs, info = env.reset(seed=args.seed + episode)
    env.close()
    summary = {
        "simulator": "highway_env",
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
    p.add_argument("--steps", type=int, default=600)
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/highway")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
