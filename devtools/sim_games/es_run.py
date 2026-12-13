"""Endless Sky (free open-source space game) as a test world: which screen is open?

Development only. Endless Sky is installed from the system package manager
(``apt-get install endless-sky``; GPL-3.0 code, CC-BY-SA art) and is never
redistributed here. It runs offline on a private Xvfb display with its own config
folder. Mouse clicks don't reach the game under Xvfb, so this script writes a
small save of its own (pilot landed on a chosen planet, with a Sparrow copied from
the game's data) and drives the game with keyboard shortcuts only.

Each screenshot is labelled with the screen the script itself opened:

    landed (planet view), flying (in space), map (galaxy map), info (pilot info)

Planets are split by star-system name into train and test, so the fresh test only
uses star systems the model never saw.

    python3 devtools/sim_games/es_run.py frames --split train --planets 30 --out .dev-data/sims/runs/es-train
    python3 devtools/sim_games/es_run.py frames --split test --planets 12 --out .dev-data/sims/runs/es-test

Needs Xvfb, xdotool and ImageMagick ``import``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

ES = shutil.which("endless-sky") or "/usr/games/endless-sky"
DATA = Path("/usr/share/games/endless-sky/data")
LABELS = ["landed", "flying", "map", "info"]
HUMAN = ("Republic", "Free Worlds", "Syndicate", "Independent", "Neutral")


def split_of(system: str) -> str:
    return (
        "test"
        if int(hashlib.sha256(system.encode()).hexdigest(), 16) % 4 == 0
        else "train"
    )


def planets(split: str) -> list:
    """(system, planet) pairs with a spaceport in human space, from the game data."""
    ms = (DATA / "map systems.txt").read_text()
    mp = (DATA / "map planets.txt").read_text()
    ports = set(
        re.findall(r'^planet "?([^"\n]+?)"?\s*\n(?:\t.*\n)*?\tspaceport', mp, re.M)
    )
    out = []
    for m in re.finditer(r'^system "?([^"\n]+?)"?\s*\n((?:\t.*\n|\s*\n)*)', ms, re.M):
        name, body = m.group(1), m.group(2)
        gov = re.search(r'^\tgovernment "?([^"\n]+?)"?\s*$', body, re.M)
        if not gov or gov.group(1) not in HUMAN or split_of(name) != split:
            continue
        for o in re.findall(r'^\t+object "?([^"\n]+?)"?\s*$', body, re.M):
            if o in ports:
                out.append((name, o))
    return out


def sparrow_block() -> str:
    for f in sorted((DATA / "human").glob("*.txt")):
        m = re.search(r'^ship "?Sparrow"?\s*\n((?:\t.*\n|\s*\n)+)', f.read_text(), re.M)
        if m:
            return m.group(1).rstrip("\n") + "\n"
    raise RuntimeError("Sparrow not found in the game data")


def write_save(cfg: Path, system: str, planet: str) -> None:
    saves = cfg / "saves"
    saves.mkdir(parents=True, exist_ok=True)
    for f in saves.glob("*.txt"):
        f.unlink()
    (saves / "Test Pilot.txt").write_text(
        f'pilot Test Pilot\ndate 16 11 3013\nsystem "{system}"\nplanet "{planet}"\n'
        '"flagship index" 0\naccount\n\tcredits 100000\n'
        'ship "Sparrow"\n\tname "Test Bird"\n' + sparrow_block()
        + f'\tcrew 1\n\tfuel 300\n\tshields 1400\n\thull 300\n\tsystem "{system}"\n\tplanet "{planet}"\n'
    )  # fmt: skip
    (cfg / "recent.txt").write_text(str(saves / "Test Pilot.txt") + "\n")


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    pool = planets(args.split)
    rng.shuffle(pool)
    pool = pool[: args.planets]
    cfg = out / "cfg"
    env = dict(
        os.environ, DISPLAY=args.display, SDL_AUDIODRIVER="dummy",
        LIBGL_ALWAYS_SOFTWARE="1", HOME=str(out / "home"),
    )  # fmt: skip
    xvfb = subprocess.Popen(
        ["Xvfb", args.display, "-screen", "0", "1600x900x24"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    time.sleep(1.5)
    t0, rows = time.time(), []
    truth = open(out / "truth.jsonl", "w")
    log = open(out / "es.log", "w")

    def key(*keys, hold=0.0):
        w = subprocess.run(
            ["xdotool", "search", "--class", "endless"], env=env,
            capture_output=True, text=True, timeout=10,
        ).stdout.split()  # fmt: skip
        if not w:
            return
        if hold:
            subprocess.run(
                ["xdotool", "keydown", "--window", w[-1], *keys], env=env, timeout=10
            )
            time.sleep(hold)
            subprocess.run(
                ["xdotool", "keyup", "--window", w[-1], *keys], env=env, timeout=10
            )
        else:
            subprocess.run(
                ["xdotool", "key", "--window", w[-1], *keys], env=env, timeout=10
            )

    def shot(label, ep, system, planet):
        p = out / f"frame_{len(rows):05d}.jpg"
        subprocess.run(
            ["import", "-window", "root", "-crop", "1500x800+50+50", "-quality", "90", str(p)],
            env=env, check=True, timeout=20,
        )  # fmt: skip
        row = {
            "frame": p.name,
            "episode": ep,
            "scene": label,
            "system": system,
            "planet": planet,
        }
        rows.append(row)
        truth.write(json.dumps(row) + "\n")
        truth.flush()

    try:
        for ep, (system, planet) in enumerate(pool):
            (cfg).mkdir(parents=True, exist_ok=True)
            write_save(cfg, system, planet)
            proc = subprocess.Popen(
                [ES, "-c", str(cfg) + "/"], env=env, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True,
            )  # fmt: skip
            time.sleep(args.warmup)
            key("e")  # enter ship: landed on the planet
            time.sleep(5)
            for rnd in range(args.rounds):
                if rnd == 0:  # later "landed" shots were often still in flight
                    shot("landed", ep, system, planet)
                key("i")
                time.sleep(2)
                shot("info", ep, system, planet)
                key("Escape")
                time.sleep(1.5)
                key("d")  # depart
                time.sleep(7)
                key("Return")  # close a help window if one is open
                time.sleep(1)
                for _ in range(2):
                    key(rng.choice(["Left", "Right"]), hold=rng.uniform(0.2, 1.0))
                    key("Up", hold=rng.uniform(0.5, 2.0))
                    time.sleep(1)
                    shot("flying", ep, system, planet)
                key("m")
                time.sleep(2)
                key("Return")  # the map's own help box, the first time
                time.sleep(1)
                shot("map", ep, system, planet)
                key("Escape")
                time.sleep(1)
                key("l")  # land again
                time.sleep(9)
                key("Return")
                time.sleep(1)
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    finally:
        truth.close()
        xvfb.terminate()
    summary = {
        "simulator": "endless_sky",
        "split": args.split,
        "frames": len(rows),
        "planets": [p for _, p in pool],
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
    f.add_argument("--planets", type=int, default=30)
    f.add_argument(
        "--rounds",
        type=int,
        default=1,
        help="cycles per planet; >1 is unreliable: landing again often has not finished",
    )
    f.add_argument("--warmup", type=float, default=25.0)
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--display", default=":94")
    f.add_argument("--out", required=True)
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
