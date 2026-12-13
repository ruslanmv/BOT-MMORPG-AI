"""OpenTTD (free open-source transport tycoon) as a test world: which climate is this map?

Development only. OpenTTD and the free OpenGFX graphics are installed from the
system package manager (``apt-get install openttd openttd-opengfx``; GPL-2.0) and
are never redistributed here. Each game is a brand-new random map started with
``-g -G <seed>`` and a config that sets the climate, so the label is known truth:

    temperate, arctic (sub-arctic), tropic (sub-tropical), toyland

The camera scrolls to random places between screenshots. Train and test use
different map seeds (pass a different --seed), so the fresh test only sees maps
the model never saw. The toolbar and status bar are cropped away. Runs offline on a
private Xvfb display. Needs Xvfb, xdotool and ImageMagick ``import``.

    python3 devtools/sim_games/ottd_run.py frames --games 24 --seed 1 --out .dev-data/sims/runs/ottd-train
    python3 devtools/sim_games/ottd_run.py frames --games 12 --seed 900 --out .dev-data/sims/runs/ottd-test
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import signal
import subprocess
import time
from pathlib import Path

OPENTTD = shutil.which("openttd") or "/usr/games/openttd"
LABELS = ["temperate", "arctic", "tropic", "toyland"]
CROP = (0, 24, 1024, 752)  # map view only (left, top, right, bottom) at 1024x768


def usable(img_path: Path) -> bool:
    """False when much of the view is off the map edge (black)."""
    from PIL import Image

    im = Image.open(img_path).convert("L").resize((64, 48))
    dark = sum(1 for v in im.getdata() if v < 12)
    return dark < 0.15 * 64 * 48


def config(path: Path, climate: str) -> None:
    path.write_text(
        "[game_creation]\n"
        f"landscape = {climate}\n"
        "map_x = 8\nmap_y = 8\n"
        "[misc]\nresolution = 1024,768\nfullscreen = false\n"
    )


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    env = dict(
        os.environ,
        DISPLAY=args.display,
        SDL_AUDIODRIVER="dummy",
        HOME=str(out / "home"),
    )
    xvfb = subprocess.Popen(
        ["Xvfb", args.display, "-screen", "0", "1024x768x24"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    time.sleep(1.5)
    t0, rows = time.time(), []
    truth = open(out / "truth.jsonl", "w")
    log = open(out / "openttd.log", "w")
    try:
        for g in range(args.games):
            climate = LABELS[g % len(LABELS)]
            map_seed = args.seed * 1000 + g
            cfg = out / f"game-{g}.cfg"
            config(cfg, climate)
            proc = subprocess.Popen(
                [OPENTTD, "-g", "-G", str(map_seed), "-c", str(cfg), "-s", "null", "-m", "null",
                 "-r", "1024x768"],
                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
            time.sleep(args.warmup)
            probe = out / "probe.jpg"
            for _ in range(30):  # wait until the new map is drawn (slow on a busy CPU)
                subprocess.run(
                    ["import", "-window", "root", str(probe)], env=env, timeout=20
                )
                if usable(probe):
                    break
                time.sleep(2)
            probe.unlink(missing_ok=True)
            for _ in range(args.shots):
                if proc.poll() is not None:
                    break
                keys = [
                    rng.choice(["Left", "Right", "Up", "Down"])
                    for _ in range(rng.randint(2, 8))
                ]
                subprocess.run(
                    ["xdotool", "key", "--delay", "120", *keys], env=env, timeout=20
                )
                time.sleep(1.0)
                p = out / f"frame_{len(rows):05d}.jpg"
                subprocess.run(
                    ["import", "-window", "root", "-crop",
                     f"{CROP[2] - CROP[0]}x{CROP[3] - CROP[1]}+{CROP[0]}+{CROP[1]}",
                     "-quality", "90", str(p)],
                    env=env, check=True, timeout=20,
                )  # fmt: skip
                if not usable(p):
                    p.unlink(missing_ok=True)
                    continue
                row = {
                    "frame": p.name,
                    "episode": g,
                    "scene": climate,
                    "map_seed": map_seed,
                }
                rows.append(row)
                truth.write(json.dumps(row) + "\n")
                truth.flush()
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
    finally:
        truth.close()
        xvfb.terminate()
    summary = {
        "simulator": "openttd",
        "frames": len(rows),
        "games": args.games,
        "seed": args.seed,
        "scenes": {c: sum(r["scene"] == c for r in rows) for c in LABELS},
        "seconds": round(time.time() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frames")
    f.add_argument("--games", type=int, default=24)
    f.add_argument("--shots", type=int, default=20)
    f.add_argument("--warmup", type=float, default=25.0)
    f.add_argument("--seed", type=int, default=1, help="map seeds are seed*1000+game")
    f.add_argument("--display", default=":95")
    f.add_argument("--out", required=True)
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
