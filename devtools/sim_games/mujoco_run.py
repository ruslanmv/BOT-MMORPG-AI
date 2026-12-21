"""MuJoCo Humanoid recorder for the model factory (dev only; MuJoCo + Gymnasium: Apache-2.0 / MIT).

The 3D humanoid (Gymnasium Humanoid-v5, rendered with EGL on CPU) gets random actions, some
episodes gentler than others so it stays up for different times. Every `--every` steps we save
the frame and the label straight from the simulator (torso height, qpos[2]):

  pose: standing (z >= 1.1) | falling (0.5 <= z < 1.1) | down (z < 0.5)

Train and test use different episode seeds (`--seed`), so the fresh test is on new falls.

  MUJOCO_GL=egl .dev-data/sims/venv-mujoco/bin/python devtools/sim_games/mujoco_run.py frames --episodes 40 --seed 1 --out RUN
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("PYOPENGL_PLATFORM", "egl")


def pose(z: float) -> str:
    return "standing" if z >= 1.1 else "falling" if z >= 0.5 else "down"


def run_frames(args) -> dict:
    import gymnasium as gym
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    env = gym.make(
        "Humanoid-v5",
        render_mode="rgb_array",
        width=640,
        height=360,
        terminate_when_unhealthy=False,
    )
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for ep in range(args.episodes):
            seed = args.seed + ep
            rnd = random.Random(seed)
            gentle = rnd.choice(
                [0.1, 0.25, 0.5, 1.0]
            )  # how strong the random actions are this episode
            env.reset(seed=seed)
            env.action_space.seed(seed)
            for step in range(1, args.steps + 1):
                env.step(env.action_space.sample() * gentle)
                if step % args.every:
                    continue
                z = float(env.unwrapped.data.qpos[2])
                name = f"frame_{n:05d}.png"
                Image.fromarray(env.render()).resize((320, 180)).save(out / name)
                row = {"frame": name, "episode": f"seed{seed}", "step": step, "scene": pose(z),
                       "torso_z": round(z, 3), "action_scale": gentle}  # fmt: skip
                tf.write(json.dumps(row) + "\n")
                counts[row["scene"]] = counts.get(row["scene"], 0) + 1
                n += 1
    env.close()
    summary = {"simulator": "mujoco_humanoid", "frames": n, "episodes": args.episodes,
               "seeds": [args.seed, args.seed + args.episodes - 1], "scenes": counts,
               "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--episodes", type=int, default=40)
    p.add_argument("--steps", type=int, default=150)
    p.add_argument("--every", type=int, default=2)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default=".dev-data/sims/runs/mujoco")
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
