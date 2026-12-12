"""Knights Archers Zombies (PettingZoo butterfly, Farama, free, MIT) as a test world (development only).

An original top-down fantasy game: knights and archers defend the bottom of the
field while zombies walk down from the top. Records the whole field with the true
answer for each picture, read from the game's own zombie list: is there danger?
``danger`` (a zombie in the bottom third, close to the defenders' line) or
``safe`` (no zombie in the bottom half).
Pictures with the lowest zombie between those zones are left out (``scene:
null``) so the test is fair. The heroes move and attack at random.

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/kaz_run.py \
        frames --steps 3000 --seed 1 --out .dev-data/sims/runs/kaz1

Needs ``pip install "pettingzoo[butterfly]"`` (setup.sh kaz). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

H = 720  # the field is 1280 x 720
FAR, DANGER = 0.5, 0.66  # parts of the field height (top = 0)
OUT_SIZE = (320, 180)


def danger_scene(zombie_bottoms: list[float], height: float = H) -> str | None:
    lowest = max(zombie_bottoms) / height if zombie_bottoms else 0.0
    if lowest > DANGER:
        return "danger"
    if lowest < FAR:
        return "safe"
    return None


def run_frames(args) -> dict:
    from pettingzoo.butterfly import knights_archers_zombies_v11 as kaz
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = kaz.parallel_env(
        render_mode="rgb_array",
        num_archers=2,
        num_knights=2,
        max_zombies=10,
        max_cycles=900,
    )
    t0, n, episode, counts = time.monotonic(), 0, 1, {}
    env.reset(seed=args.seed)
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            if not env.agents:  # everyone is out or time is up: a new game
                episode += 1
                env.reset(seed=args.seed * 1000 + episode)
            env.step({a: rnd.randrange(env.action_space(a).n) for a in env.agents})
            if step % args.every == 0 and env.agents:
                zombies = [float(z.rect.bottom) for z in env.unwrapped.zombie_list]
                scene = danger_scene(zombies)
                name = f"frame_{n:05d}.png"
                Image.fromarray(env.render()).resize(OUT_SIZE).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "scene": scene,
                    "zombies": len(zombies),
                    "lowest": round(max(zombies) / H, 3) if zombies else None,
                }
                tf.write(json.dumps(row) + "\n")
                counts[scene or "left_out"] = counts.get(scene or "left_out", 0) + 1
                n += 1
    env.close()
    summary = {
        "simulator": "kaz",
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
    p.add_argument("--out", default=".dev-data/sims/runs/kaz")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
