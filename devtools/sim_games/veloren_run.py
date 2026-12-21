"""Veloren recorder for the model factory (dev only; game GPL-3.0, official nightly in $VEL).

Runs the real Veloren client (voxygen, wgpu GL backend on llvmpipe under Xvfb) in single player on a NEW world
made from --seed, enters "Spectate World" (free camera, no character) and flies around. The label is the time of
day we set with the game's own chat command, so the answer comes from the game:

  time: dawn (/time 06:00) | noon (/time 12:00) | dusk (/time 18:45) | night (/time 00:30)

Pictures are a centre crop of the 1280x720 screen (x 300-1100, y 200-550), so the chat (which echoes "Time changed
to ..."), the minimap and the tutorial button are never in a training picture. Train and fresh-test use different
world seeds, so the test world was never seen.
Menu clicks are at fixed positions for 1280x720 (verified 2026-12-21 with build 3c8b90d2). Chat commands: Escape
closes any map/menu, "/" opens the chat box, then the command is typed slowly; the times are numeric so a stray key
can do little. Screens are grabbed in a thread while the main thread flies the camera.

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
import threading
import time
from pathlib import Path

TIMES = {"dawn": "06:00", "noon": "12:00", "dusk": "18:45", "night": "00:30"}
CROP = (300, 200, 1100, 550)


def x(env, *args):
    subprocess.run(["xdotool", *map(str, args)], env=env, capture_output=True)


def chat(env, text: str) -> None:
    x(env, "key", "Escape")
    time.sleep(0.8)
    x(env, "key", "Escape")
    time.sleep(0.8)
    x(env, "key", "slash")  # opens the chat box with "/" already typed
    time.sleep(2.0)
    x(env, "type", "--delay", "160", text.lstrip("/"))
    time.sleep(0.6)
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
    x(env, "keydown", "space")  # fly up out of the dark spawn hollow
    time.sleep(2.0)
    x(env, "keyup", "space")
    return p


class Grabber:
    """Grab the screen every `every` seconds in a thread while the main thread flies the camera."""

    def __init__(self, display: str, out: Path, every: float):
        self.display, self.out, self.every = display, out, every
        self.label, self.meta, self.rows, self.n = None, {}, [], 0
        self.stop = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop.is_set():
            t0 = time.monotonic()
            lab, meta = self.label, dict(self.meta)
            if lab is not None:
                name = f"frame_{self.n:05d}.png"
                if grab(self.display, self.out / name) and self.label == lab:
                    self.rows.append({"frame": name, "scene": lab, **meta})
                    self.n += 1
            self.stop.wait(max(0.0, self.every - (time.monotonic() - t0)))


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
    p.add_argument("--every", type=float, default=0.5)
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
    t0 = time.monotonic()
    game = start(a, env)
    g = Grabber(a.display, out, a.every)
    g.t.start()
    try:
        for cyc in range(a.cycles):
            labels = list(TIMES)
            rnd.shuffle(labels)
            for lab in labels:
                g.label = (
                    None  # no pictures while the command is typed or the sky changes
                )
                chat(env, f"/time {TIMES[lab]}")
                time.sleep(3)
                g.meta = {
                    "episode": f"seed{a.seed}-c{cyc}-{lab}",
                    "world_seed": a.seed,
                    "cycle": cyc,
                }
                g.label = lab
                t_end = time.monotonic() + a.seconds
                while (
                    time.monotonic() < t_end and game.poll() is None
                ):  # fly: turn, then move a moment
                    x(
                        env,
                        "mousemove_relative",
                        "--",
                        rnd.randint(-250, 250),
                        rnd.randint(-30, 30),
                    )
                    key = rnd.choice(["w", "w", "w", "space", "shift"])
                    x(env, "keydown", key)
                    time.sleep(rnd.uniform(0.5, 1.5))
                    x(env, "keyup", key)
                    time.sleep(rnd.uniform(0.5, 1.5))
                g.label = None
    finally:
        g.stop.set()
        g.t.join(timeout=5)
        game.kill()
        game.wait()
        shutil.rmtree(ud, ignore_errors=True)
    counts: dict = {}
    with open(out / "truth.jsonl", "w") as tf:
        for r in g.rows:
            tf.write(json.dumps(r) + "\n")
            counts[r["scene"]] = counts.get(r["scene"], 0) + 1
    s = {"simulator": "veloren", "frames": g.n, "world_seed": a.seed, "cycles": a.cycles, "scenes": counts,
         "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    print(json.dumps(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
