"""Flare (free open-source action RPG) as an MMORPG-like test world: labeled screenshots.

Development only. Flare is installed from the system package manager
(``apt-get install flare-game``; engine GPL-3.0, art CC-BY-SA 3.0) and is never
redistributed by this project. It runs fully offline on a private virtual screen
with its own config folder, so the bot may press keys here. Nothing in this file
touches a real online game.

    python3 devtools/sim_games/flare_run.py frames --rounds 20 --out .dev-data/sims/runs/flare1

The script starts Flare on a new Xvfb display, loads the saved character in
``flare_profile/`` (made in this project, no intro cutscene), then
repeatedly walks around and opens one panel at a time. Each screenshot is saved
with the panel the script itself opened, so the label is known truth:

    walking, inventory, character, powers, log, game_menu

Needs: Xvfb, xdotool and ImageMagick ``import`` (all from apt).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

FLARE = "/usr/games/flare"
# Clicks inside Flare's 640x480 window (measured on Flare 1.14, Empyrean campaign).
PLAY_GAME = (320, 382)
LOAD_GAME = (406, 398)
PANELS = {
    "inventory": "i",
    "character": "c",
    "powers": "p",
    "log": "l",
    "game_menu": "Escape",
}
WALK_KEYS = ["w", "a", "s", "d"]
LABELS = ["walking", *PANELS]


class Flare:
    def __init__(self, display: str, home: Path):
        self.display, self.home = display, home
        self.env = dict(
            os.environ,
            DISPLAY=display,
            SDL_AUDIODRIVER="dummy",
            LIBGL_ALWAYS_SOFTWARE="1",
            XDG_CONFIG_HOME=str(home / "config"),
            XDG_DATA_HOME=str(home / "data"),
        )
        self.xvfb = self.game = None
        self.wid = ""
        self.origin = (0, 0)

    def _x(self, *args: str) -> str:
        return subprocess.run(
            ["xdotool", *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        ).stdout.strip()

    def start(self) -> None:
        if self.home.exists():
            shutil.rmtree(self.home)  # fresh profile: same menus every time
        self.home.mkdir(parents=True)
        # Settings (movement type already chosen) and one saved character, so the
        # game starts without the first-run dialog or the intro cutscene.
        prof = Path(__file__).resolve().parent / "flare_profile"
        shutil.copytree(prof / "config", self.home / "config" / "flare")
        shutil.copytree(prof / "saves", self.home / "data" / "flare" / "saves")
        self.xvfb = subprocess.Popen(
            ["Xvfb", self.display, "-screen", "0", "1280x720x24"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1.5)
        self.game = subprocess.Popen(
            [FLARE], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        for _ in range(60):
            time.sleep(0.5)
            self.wid = self._x("search", "--name", "Flare").split("\n")[0]
            if self.wid:
                break
        if not self.wid:
            raise RuntimeError("Flare window did not appear")
        time.sleep(4)
        self._x("windowfocus", "--sync", self.wid)
        geo = self._x("getwindowgeometry", self.wid)
        pos = geo.split("Position:")[1].split()[0].split(",")
        self.origin = (int(pos[0]), int(pos[1]))

    def click(self, xy, wait=2.5) -> None:
        self._x(
            "mousemove",
            str(self.origin[0] + xy[0]),
            str(self.origin[1] + xy[1]),
            "click",
            "1",
        )
        time.sleep(wait)

    def key(self, k: str, hold: float = 0.0) -> None:
        self._x("windowfocus", self.wid)
        if hold:
            self._x("keydown", k)
            time.sleep(hold)
            self._x("keyup", k)
        else:
            self._x("key", k)

    def load_character(self) -> None:
        """Load the saved character from flare_profile (no intro cutscene)."""
        self.click(PLAY_GAME)
        self.click(LOAD_GAME, wait=4)
        for _ in range(20):
            if self.in_game():
                return
            time.sleep(1)
        raise RuntimeError("Flare did not reach gameplay (still in a menu)")

    def in_game(self) -> bool:
        """Gameplay shows the red health bar in the top-left corner of the window."""
        shot = self.home / "probe.png"
        try:
            self.shot(shot)
            txt = subprocess.run(
                ["convert", str(shot), "-crop", "50x6+4+4", "-scale", "1x1!", "txt:-"],
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            ).stdout
            r, g, b = (float(v) for v in txt.split("(")[1].split(")")[0].split(",")[:3])
        except (OSError, IndexError, ValueError, subprocess.SubprocessError):
            return False
        return r > 120 and r > 2 * g and r > 2 * b

    def shot(self, path: Path) -> None:
        subprocess.run(
            ["import", "-window", self.wid, str(path)],
            env=self.env,
            timeout=20,
            check=True,
            capture_output=True,
        )

    def stop(self) -> None:
        for p in (self.game, self.xvfb):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    fl = Flare(args.display, Path(args.home))
    t0, counts, n = time.monotonic(), {}, 0
    try:
        fl.start()
        fl.load_character()
        with open(out / "truth.jsonl", "w") as tf:
            for r in range(args.rounds):
                order = list(LABELS)
                rnd.shuffle(order)
                for label in order:
                    fl.key(
                        rnd.choice(WALK_KEYS), hold=rnd.uniform(0.3, 1.2)
                    )  # move a little
                    if label != "walking":
                        fl.key(PANELS[label])
                        time.sleep(0.8)
                    name = f"frame_{n:05d}.png"
                    fl.shot(out / name)
                    if label != "walking":
                        fl.key(PANELS[label])  # close it again
                        time.sleep(0.5)
                    tf.write(
                        json.dumps({"frame": name, "scene": label, "round": r}) + "\n"
                    )
                    counts[label] = counts.get(label, 0) + 1
                    n += 1
    finally:
        fl.stop()
    summary = {
        "simulator": "flare",
        "frames": n,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--rounds", type=int, default=10)
    p.add_argument("--out", default=".dev-data/sims/runs/flare")
    p.add_argument("--home", default=".dev-data/sims/flare-home")
    p.add_argument("--display", default=":91")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
