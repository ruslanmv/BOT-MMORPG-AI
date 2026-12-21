"""Veloren recorder for the model factory (dev only; game GPL-3.0, official nightly in $VEL).

Runs the real Veloren client (voxygen, wgpu GL backend on llvmpipe under Xvfb) in single player on a NEW world
made from --seed, enters "Spectate World" (free camera, no character) and flies around. The label is the time of
day we set with the game's own chat command, so the answer comes from the game:

  time: dawn (/time dawn) | noon (/time noon) | dusk (/time dusk) | night (/time midnight)

Pictures are a centre crop of the 1280x720 screen (x 300-1100, y 200-550), so the chat (which echoes "Time changed
to ..."), the minimap and the tutorial button are never in a training picture. Train and fresh-test use different
world seeds, so the test world was never seen.
Menu clicks are at fixed positions for 1280x720 (verified 2026-12-21 with build 3c8b90d2).

  VEL=/home/user/Veloren python3 devtools/sim_games/veloren_run.py frames --seed 101 --cycles 3 --display :93 --out RUN
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

TIMES = {"dawn": "dawn", "noon": "noon", "dusk": "dusk", "night": "midnight"}
CROP = (300, 200, 1100, 550)


def x(env, *args):
    subprocess.run(["xdotool", *map(str, args)], env=env, capture_output=True)


def chat(env, text: str) -> None:
    x(env, "key", "Return")
    time.sleep(1.5)
    x(env, "type", "--delay", "150", text)
    time.sleep(0.5)
    x(env, "key", "Return")
    time.sleep(1.0)


def grab(display: str, path: Path) -> bool:
    raw = path.with_suffix(".full.png")
    r = subprocess.run(
        ["import", "-display", display, "-window", "root", str(raw)],
        capture_output=True,
    )
    if r.returncode or not raw.exists():
        return False
    from PIL import Image

    Image.open(raw).convert("RGB").crop(CROP).resize((320, 140)).save(path)
    raw.unlink()
    return True


def start(a, env) -> subprocess.Popen:
    vel = Path(os.environ.get("VEL", "/home/user/Veloren"))
    p = subprocess.Popen(
        [str(vel / "veloren-voxygen")],
        cwd=vel,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(40)
    x(env, "mousemove", 640, 361, "click", 1)  # Singleplayer
    time.sleep(10)
    x(env, "mousemove", 152, 634, "click", 1)  # New world
    time.sleep(5)
    x(env, "mousemove", 150, 107, "click", 1)  # select it
    time.sleep(4)
    x(env, "mousemove", 430, 89, "click", 1)  # seed field
    x(env, "key", "ctrl+a")
    x(env, "type", "--delay", "120", str(a.seed))
    time.sleep(1)
    x(env, "mousemove", 458, 155, "click", 1)  # Play: generates the world
    time.sleep(a.worldgen)
    x(env, "mousemove", 481, 692, "click", 1)  # Spectate World
    time.sleep(40)
    return p


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument(
        "--seed", type=int, default=101, help="world seed (train and test must differ)"
    )
    p.add_argument(
        "--cycles", type=int, default=3, help="rounds through the four times of day"
    )
    p.add_argument(
        "--seconds", type=float, default=24, help="flying per time of day per cycle"
    )
    p.add_argument("--every", type=float, default=0.6)
    p.add_argument("--worldgen", type=float, default=110)
    p.add_argument("--display", default=":93")
    p.add_argument("--out", default=".dev-data/sims/runs/veloren")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ud = Path(tempfile.mkdtemp(prefix="vel-"))
    env = dict(
        os.environ, DISPLAY=a.display, WGPU_BACKEND="gl", VELOREN_USERDATA=str(ud)
    )
    rnd = random.Random(a.seed)
    t0, n, counts = time.monotonic(), 0, {}
    game = start(a, env)
    try:
        with open(out / "truth.jsonl", "w") as tf:
            for cyc in range(a.cycles):
                labels = list(TIMES)
                rnd.shuffle(labels)
                for lab in labels:
                    chat(env, f"/time {TIMES[lab]}")
                    time.sleep(3)  # let the sky settle
                    t_end = time.monotonic() + a.seconds
                    k = 0
                    while time.monotonic() < t_end and game.poll() is None:
                        if (
                            k % 6 == 0
                        ):  # fly: turn, then move forward (sometimes up) for a moment
                            x(
                                env,
                                "mousemove_relative",
                                "--",
                                rnd.randint(-250, 250),
                                rnd.randint(-40, 40),
                            )
                            key = rnd.choice(["w", "w", "w", "space"])
                            x(env, "keydown", key)
                            time.sleep(rnd.uniform(0.4, 1.5))
                            x(env, "keyup", key)
                        name = f"frame_{n:05d}.png"
                        if grab(a.display, out / name):
                            row = {"frame": name, "episode": f"seed{a.seed}-c{cyc}-{lab}", "world_seed": a.seed,
                                   "scene": lab, "cycle": cyc}  # fmt: skip
                            tf.write(json.dumps(row) + "\n")
                            tf.flush()
                            counts[lab] = counts.get(lab, 0) + 1
                            n += 1
                        k += 1
                        time.sleep(a.every)
    finally:
        game.kill()
        game.wait()
        shutil.rmtree(ud, ignore_errors=True)
    s = {"simulator": "veloren", "frames": n, "world_seed": a.seed, "cycles": a.cycles, "scenes": counts,
         "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    print(json.dumps(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
