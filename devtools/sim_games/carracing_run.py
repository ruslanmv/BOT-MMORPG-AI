"""CarRacing (Gymnasium, free, MIT): a top-down race track as a test world (development only).

Records the driver's view (the 96x84 road picture the game gives a player-bot) with
the true answer for each picture, read from the track itself: does the road ahead
turn left, go straight or turn right? A simple driver follows the track so every
kind of bend shows up. Bends between "straight" and "turn" are left out
(``scene: null``) so the test is fair.

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/carracing_run.py \
        frames --tracks 6 --seed 1 --out .dev-data/sims/runs/cr1

Needs ``pip install gymnasium box2d`` (setup.sh carracing). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

LOOK = 8  # track tiles ahead (about what the picture shows)
STRAIGHT, TURN = 0.12, 0.35  # radians of bend over LOOK tiles


def _wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def _nearest(track, x: float, y: float, hint: int) -> int:
    n = len(track)
    best, bi = 1e18, hint
    for k in range(-15, 40):  # the car only moves forward along the track
        i = (hint + k) % n
        d = (track[i][2] - x) ** 2 + (track[i][3] - y) ** 2
        if d < best:
            best, bi = d, i
    return bi


def bend(track, i: int) -> float:
    """Signed bend of the road ahead: + is a left turn, - a right turn."""
    return _wrap(track[(i + LOOK) % len(track)][1] - track[i][1])


def scene_for(b: float) -> str | None:
    if abs(b) < STRAIGHT:
        return "straight"
    if abs(b) > TURN:
        return "left_turn" if b > 0 else "right_turn"
    return None


def drive(u, i: int, rnd: random.Random) -> list[float]:
    """Steer toward a point a few tiles ahead; slow down for bends."""
    tr = u.track
    tx, ty = tr[(i + 5) % len(tr)][2:4]
    hull = u.car.hull
    f = hull.GetWorldVector((0, 1))
    dx, dy = tx - hull.position[0], ty - hull.position[1]
    ang = math.atan2(f[0] * dy - f[1] * dx, f[0] * dx + f[1] * dy)
    steer = max(-1.0, min(1.0, -2.5 * ang + rnd.gauss(0, 0.08)))
    speed = math.hypot(*hull.linearVelocity)
    limit = 32 if abs(bend(tr, i)) > TURN else 45
    gas = 0.5 if speed < limit else 0.0
    brake = 0.4 if speed > limit + 8 else 0.0
    return [steer, gas, brake]


def run_frames(args) -> dict:
    import gymnasium as gym
    import numpy as np
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = gym.make("CarRacing-v3", render_mode="rgb_array")
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for ep in range(1, args.tracks + 1):
            obs, _ = env.reset(seed=args.seed * 1000 + ep)
            u, i = env.unwrapped, 0
            for step in range(1, args.steps + 1):
                hull = u.car.hull
                i = _nearest(u.track, hull.position[0], hull.position[1], i)
                obs, _r, term, trunc, _info = env.step(np.array(drive(u, i, rnd)))
                if (
                    step > 50 and step % args.every == 0
                ):  # skip the zoom-in at the start
                    b = bend(u.track, i)
                    name = f"frame_{n:05d}.png"
                    # the bottom bar shows the current steering: cut it off so the
                    # model must read the road, not copy the driver
                    Image.fromarray(obs[:84]).save(out / name)
                    row = {
                        "frame": name,
                        "step": step,
                        "episode": ep,
                        "scene": scene_for(b),
                        "bend": round(b, 3),
                        "tile": i,
                        "speed": round(math.hypot(*hull.linearVelocity), 1),
                    }
                    tf.write(json.dumps(row) + "\n")
                    k = row["scene"] or "in_between"
                    counts[k] = counts.get(k, 0) + 1
                    n += 1
                if term or trunc:
                    break
    env.close()
    summary = {
        "simulator": "carracing",
        "frames": n,
        "tracks": args.tracks,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--tracks", type=int, default=6)
    p.add_argument("--steps", type=int, default=900, help="steps per track")
    p.add_argument("--every", type=int, default=3)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/carracing")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
