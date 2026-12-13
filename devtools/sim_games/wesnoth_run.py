"""Battle for Wesnoth (free open-source strategy) as a test world: which faction is this?

Development only. Wesnoth is installed from the system package manager
(``apt-get install wesnoth``; GPL-2.0) and is never redistributed here. It runs
offline on a private Xvfb display with its own HOME. Nobody presses anything: the
game's own AI plays both sides (``--controller 1:ai --controller 2:ai``).

    python3 devtools/sim_games/wesnoth_run.py frames --split train --games 30 --out .dev-data/sims/runs/wes-train
    python3 devtools/sim_games/wesnoth_run.py frames --split test --games 12 --out .dev-data/sims/runs/wes-test

Both sides of each match play the SAME faction (a mirror match), so every unit on
screen belongs to it and the label is known truth:

    loyalists, rebels, northerners, undead, knalgans, drakes

Maps are split by name into train and test, so the fresh test only uses maps the
model never saw. Screenshots are cropped to the map (no sidebar). Needs Xvfb and
ImageMagick ``import``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

WESNOTH = shutil.which("wesnoth") or "/usr/games/wesnoth"
SCEN = Path("/usr/share/games/wesnoth/1.16/data/multiplayer/scenarios")
FACTIONS = {
    "loyalists": "Loyalists",
    "rebels": "Rebels",
    "northerners": "Northerners",
    "undead": "Undead",
    "knalgans": "Knalgan Alliance",
    "drakes": "Drakes",
}
LABELS = list(FACTIONS)
CROP = (0, 30, 840, 768)  # map area at 1024x768 (left, top, right, bottom)


def split_of(name: str) -> str:
    """Stable split by map name: about one map in three is test."""
    return (
        "test"
        if int(hashlib.sha256(name.encode()).hexdigest(), 16) % 3 == 0
        else "train"
    )


def maps(split: str) -> list:
    out = []
    for f in sorted(SCEN.glob("2p_*.cfg")):
        if f.with_suffix(".lua").exists():  # scripted maps: skip
            continue
        name = f.stem[3:]
        if split_of(name) == split:
            out.append(f"multiplayer_{name}")
    return out


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    pool = maps(args.split)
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
    log = open(out / "wesnoth.log", "w")
    try:
        for g in range(args.games):
            label = LABELS[g % len(LABELS)]
            scen = rng.choice(pool)
            proc = subprocess.Popen(
                [WESNOTH, "-m", "--scenario", scen, "--controller", "1:ai", "--controller", "2:ai",
                 "--side", f"1:{FACTIONS[label]}", "--side", f"2:{FACTIONS[label]}",
                 "--nosound", "--nomusic", "--resolution", "1024x768", "--windowed",
                 "--turns", "12", "--exit-at-end", "--rng-seed", str(rng.randint(1, 10**6))],
                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
            time.sleep(args.warmup)
            for _ in range(args.shots):
                if proc.poll() is not None:
                    break
                p = out / f"frame_{len(rows):05d}.jpg"
                subprocess.run(
                    ["import", "-window", "root", "-crop",
                     f"{CROP[2] - CROP[0]}x{CROP[3] - CROP[1]}+{CROP[0]}+{CROP[1]}",
                     "-quality", "90", str(p)],
                    env=env, check=True, timeout=20,
                )  # fmt: skip
                row = {"frame": p.name, "episode": g, "scene": label, "map": scen}
                rows.append(row)
                truth.write(json.dumps(row) + "\n")
                truth.flush()
                time.sleep(args.interval)
            if proc.poll() is None:
                import signal

                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
    finally:
        truth.close()
        xvfb.terminate()
    summary = {
        "simulator": "wesnoth",
        "split": args.split,
        "frames": len(rows),
        "games": args.games,
        "maps": sorted({r["map"] for r in rows}),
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
    f.add_argument("--split", choices=["train", "test"], default="train")
    f.add_argument("--games", type=int, default=30)
    f.add_argument("--shots", type=int, default=20, help="pictures per match")
    f.add_argument("--interval", type=float, default=2.5)
    f.add_argument(
        "--warmup", type=float, default=30.0, help="seconds before the first picture"
    )
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--display", default=":96")
    f.add_argument("--out", required=True)
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
