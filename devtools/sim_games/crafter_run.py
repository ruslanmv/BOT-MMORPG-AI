"""Crafter (free, MIT): a 2D survival world like Minecraft, as a test world (development only).

Records the game picture with the true answer for each picture, read from the
game's own world map: what is on the tile the player is facing (grass, tree,
water, stone or sand)? That is what a bot needs to know before it chops, drinks
or mines. A wandering player turns in every direction; pictures where a creature
stands on that tile, or with a rarer block, are left out (``scene: null``).

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/crafter_run.py \
        frames --steps 3000 --seed 1 --out .dev-data/sims/runs/crafter1

Needs ``pip install crafter`` (setup.sh crafter). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

FACING = ["grass", "tree", "water", "stone", "sand"]
SIZE = 128  # picture size (square)


def facing_scene(world, player) -> str | None:
    x, y = player.pos[0] + player.facing[0], player.pos[1] + player.facing[1]
    material, obj = world[(x, y)]
    if obj is not None:  # a cow, zombie or other creature is in the way
        return None
    return material if material in FACING else None


def run_frames(args) -> dict:
    import crafter
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = crafter.Env(size=(SIZE, SIZE), seed=args.seed)
    env.reset()
    t0, n, episode, counts = time.monotonic(), 0, 1, {}
    move = 3
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            if rnd.random() < 0.3:  # wander: keep a direction for a while, then turn
                move = rnd.choice([1, 2, 3, 4])
            obs, _r, done, info = env.step(move if rnd.random() < 0.9 else 0)
            if step % args.every == 0:
                scene = facing_scene(env._world, env._player)
                name = f"frame_{n:05d}.png"
                Image.fromarray(obs).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "scene": scene,
                    "facing": list(env._player.facing),
                    "health": int(info["inventory"]["health"]),
                }
                tf.write(json.dumps(row) + "\n")
                k = scene or "left_out"
                counts[k] = counts.get(k, 0) + 1
                n += 1
            if done:
                episode += 1
                env = crafter.Env(size=(SIZE, SIZE), seed=args.seed * 1000 + episode)
                env.reset()
    summary = {
        "simulator": "crafter",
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
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--every", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/crafter")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
