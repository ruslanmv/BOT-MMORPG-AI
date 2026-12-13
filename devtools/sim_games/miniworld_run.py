"""Miniworld (Farama, free, Apache-2.0): small 3D rooms seen in first person, as a test world (development only).

Records the first-person picture with the true answer for each picture, read from
the game's own scene: where is the red box? ``left``, ``ahead``, ``right`` or
``not_visible`` (behind a wall or outside the view, checked by the engine's own
visibility test, and the picture must agree). Angles between those zones,
and any case where the engine and the picture disagree, are left out (``scene: null``) so
the test is fair. The player half wanders, half turns towards the box, in two worlds
(OneRoom, FourRooms).

    xvfb-run -a .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/miniworld_run.py \
        frames --steps 3000 --seed 1 --out .dev-data/sims/runs/mw1

Needs ``pip install miniworld`` and OpenGL (libglu1-mesa) plus a screen (Xvfb):
setup.sh miniworld.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

WORLDS = ["MiniWorld-OneRoom-v0", "MiniWorld-FourRooms-v0"]
AHEAD, SIDE_LO, SIDE_HI = 8.0, 15.0, 34.0  # degrees (the view is about 75 degrees wide)


def box_angle(agent_pos, agent_dir_vec, box_pos) -> float:
    """Signed angle (degrees) from where the player looks to the box: + is to the left."""
    dx, dz = box_pos[0] - agent_pos[0], box_pos[2] - agent_pos[2]
    fx, fz = agent_dir_vec[0], agent_dir_vec[2]
    # in Miniworld x points right and z points towards the viewer at dir 0
    cross = fz * dx - fx * dz
    dot = fx * dx + fz * dz
    return math.degrees(math.atan2(cross, dot))


HALF_VIEW = 37.6  # degrees from the middle to the edge of the 160-pixel-wide picture


def red_box(obs) -> tuple[int, float]:
    """Red pixels (the box is the only pure red thing) and their angle: + is left."""
    r, g, b = obs[..., 0].astype(int), obs[..., 1].astype(int), obs[..., 2].astype(int)
    mask = (r > 120) & (g < 60) & (b < 60)
    n = int(mask.sum())
    if n == 0:
        return 0, 0.0
    cx = float(mask.nonzero()[1].mean())
    w = obs.shape[1]
    return n, (w / 2 - cx) / (w / 2) * HALF_VIEW


def box_scene(
    visible: bool, angle: float, red: int = 0, red_angle: float = 0.0
) -> str | None:
    """The engine's visibility and geometry decide; the picture must agree."""
    if not visible:
        return "not_visible" if red < 5 else None
    if red < 20 or abs(red_angle - angle) > 12:  # engine and picture disagree: left out
        return None
    a = abs(angle)
    if a <= AHEAD:
        return "ahead"
    if SIDE_LO <= a <= SIDE_HI:
        return "left" if angle > 0 else "right"
    return None


def run_frames(args) -> dict:
    import gymnasium as gym
    import miniworld  # noqa: F401 -- registers the environments
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    envs = [gym.make(w, obs_width=160, obs_height=120) for w in WORLDS]
    t0, n, episode, counts = time.monotonic(), 0, 0, {}
    env, obs, left = None, None, 0
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            if env is None or left <= 0:
                episode += 1
                env = envs[episode % len(envs)]
                obs, _ = env.reset(seed=args.seed * 1000 + episode)
                left = args.episode_steps
            u = env.unwrapped
            r = rnd.random()
            if r < 0.5:  # look for the box: turn towards it, walk when it is ahead
                a = box_angle(u.agent.cam_pos, u.agent.dir_vec, u.box.pos)
                action = 0 if a > 6 else (1 if a < -6 else 2)
            else:  # wander: forward, turn left, turn right
                action = 2 if r < 0.7 else (0 if r < 0.85 else 1)
            obs, _r, term, trunc, _info = env.step(action)
            left -= 1
            if term or trunc:
                left = 0  # reached the box or out of time: a new world next step
            if step % args.every == 0:
                u = env.unwrapped
                visible = any(e is u.box for e in u.get_visible_ents())
                # angles from the camera, which sits a little in front of the player
                angle = box_angle(u.agent.cam_pos, u.agent.dir_vec, u.box.pos)
                red, red_angle = red_box(obs)
                scene = box_scene(visible, angle, red, red_angle)
                name = f"frame_{n:05d}.png"
                Image.fromarray(obs).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "world": WORLDS[episode % len(WORLDS)],
                    "scene": scene,
                    "angle": round(angle, 1),
                    "red_pixels": red,
                    "red_angle": round(red_angle, 1),
                }
                tf.write(json.dumps(row) + "\n")
                counts[scene or "left_out"] = counts.get(scene or "left_out", 0) + 1
                n += 1
    for e in envs:
        e.close()
    summary = {
        "simulator": "miniworld",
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
    p.add_argument("--episode-steps", type=int, default=150)
    p.add_argument("--out", default=".dev-data/sims/runs/miniworld")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
