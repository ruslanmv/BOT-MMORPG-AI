"""SuperTux (free open-source platformer) as a test world: which world is this level in?

Development only. SuperTux is installed from the system package manager
(``apt-get install supertux``; GPL-3.0 code, CC-BY-SA / GPL art) and is never
redistributed here. It runs offline on a private Xvfb display with its own HOME,
so the script may press keys in it.

    python3 devtools/sim_games/stx_run.py frames --split train --samples 12 --out .dev-data/sims/runs/stx-train
    python3 devtools/sim_games/stx_run.py frames --split test --samples 12 --out .dev-data/sims/runs/stx-test

Each level is opened directly from its file, Tux runs right and jumps now and then,
and screenshots are labelled with the world the level file belongs to:

    ice (Icy Island), forest (Rooted Forest), night (Halloween levels)

Levels are split by name into train and test, so the fresh test only uses levels
the model never saw. Black or almost-uniform screens (intro, death, fades) are left
out. Needs Xvfb, xdotool and ImageMagick ``import``.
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

SUPERTUX = shutil.which("supertux2") or "/usr/games/supertux2"
LEVELS = Path("/usr/share/games/supertux2/levels")
WORLDS = {"ice": "world1", "forest": "world2", "night": "halloween2014"}
LABELS = list(WORLDS)
SKIP = ("cutscene", "credits", "intro", "worldmap", "bonus", "secret")


def split_of(name: str) -> str:
    """Stable train/test split by level name: about one level in four is test."""
    return (
        "test"
        if int(hashlib.sha256(name.encode()).hexdigest(), 16) % 4 == 0
        else "train"
    )


def levels(split: str) -> list:
    out = []
    for label, folder in WORLDS.items():
        for f in sorted((LEVELS / folder).glob("*.stl")):
            if any(s in f.stem for s in SKIP) or split_of(f.stem) != split:
                continue
            out.append((label, f))
    return out


def usable(img_path: Path) -> bool:
    """False for black/fading/uniform frames (intro, death, level end)."""
    from PIL import Image, ImageStat

    st = ImageStat.Stat(Image.open(img_path).convert("L").resize((80, 60)))
    return st.mean[0] > 30 and st.stddev[0] > 18


class Game:
    def __init__(self, display: str, home: Path):
        self.display, self.home = display, home
        self.env = dict(
            os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy", HOME=str(home)
        )
        self.xvfb = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", "800x600x24"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        time.sleep(1.5)
        self.proc = None

    def key(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], env=self.env, check=False, timeout=10)

    def open_level(self, path: Path, log) -> None:
        self.close_level()
        self.proc = subprocess.Popen(
            [SUPERTUX, "--window", "--geometry", "800x600", "--renderer", "sdl",
             "--disable-sound", "--disable-music", str(path)],
            env=self.env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )  # fmt: skip
        deadline = time.time() + 60
        while time.time() < deadline:
            time.sleep(2)
            if self.proc.poll() is not None:
                raise RuntimeError(f"SuperTux stopped on {path.name}")
            wid = subprocess.run(
                ["xdotool", "search", "--class", "supertux"], env=self.env,
                capture_output=True, text=True, timeout=10,
            ).stdout.split()  # fmt: skip
            if wid:
                self.key("windowfocus", wid[-1])
                break
        time.sleep(4)
        self.key("key", "Return")  # past the level title card
        time.sleep(2)

    def shot(self, path: Path) -> None:
        subprocess.run(
            ["import", "-window", "root", "-quality", "90", str(path)],
            env=self.env, check=True, timeout=20,
        )  # fmt: skip

    def close_level(self) -> None:
        if self.proc and self.proc.poll() is None:
            import signal

            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc = None

    def close(self) -> None:
        self.close_level()
        self.xvfb.terminate()


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    pool = levels(args.split)
    if args.max_levels:
        rng.shuffle(pool)
        pool = pool[: args.max_levels]
    g = Game(args.display, out / "home")
    t0, rows, left_out = time.time(), [], 0
    log = open(out / "supertux.log", "w")
    truth = open(out / "truth.jsonl", "w")
    try:
        for label, path in pool:
            try:
                g.open_level(path, log)
            except RuntimeError as e:
                print(e, flush=True)
                continue
            g.key("keydown", "Right")
            # only 6 Halloween levels exist: more pictures from each
            for _ in range(args.samples * (3 if label == "night" else 1)):
                for _ in range(rng.randint(1, 3)):
                    if rng.random() < 0.6:
                        g.key("key", "--delay", "350", "space")  # jump
                    time.sleep(rng.uniform(0.3, 0.9))
                if rng.random() < 0.2:  # sometimes stop or turn back for variety
                    g.key("keyup", "Right")
                    g.key("key", "--delay", "500", "Left")
                    g.key("keydown", "Right")
                p = out / f"frame_{len(rows) + left_out:05d}.jpg"
                g.shot(p)
                if not usable(p):
                    p.unlink(missing_ok=True)
                    left_out += 1
                    continue
                row = {
                    "frame": p.name,
                    "episode": pool.index((label, path)),
                    "scene": label,
                    "level": path.stem,
                    "world": WORLDS[label],
                }
                rows.append(row)
                truth.write(json.dumps(row) + "\n")
                truth.flush()
            g.key("keyup", "Right")
    finally:
        g.close()
        truth.close()
    counts = {c: sum(r["scene"] == c for r in rows) for c in LABELS}
    summary = {
        "simulator": "supertux",
        "split": args.split,
        "frames": len(rows),
        "left_out": left_out,
        "levels": len(pool),
        "scenes": counts,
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
    f.add_argument("--samples", type=int, default=12, help="pictures per level")
    f.add_argument("--max-levels", type=int, default=0)
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--display", default=":97")
    f.add_argument("--out", required=True)
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
