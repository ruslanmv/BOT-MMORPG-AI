"""SuperTux 0.6.3 as a play world: keys in, the game's own Tux position out (feasibility, 2026-12-29).

A copy of a level gets one init-script that prints Tux's position every 0.1 s of game time to stdout
(``BOTPOS <tick> <x> <y>``). The tick restarts at 0 when the level restarts (Tux died). The level counts as
finished when Tux reaches the x of the level's own ``endsequence`` trigger (read from the level file).
Keys go to a private Xvfb window with xdotool. Development only; the game is never redistributed.

    python3 devtools/supertux/harness.py probe /usr/share/games/supertux2/levels/world1/welcome_antarctica.stl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

SUPERTUX = shutil.which("supertux2") or "/usr/games/supertux2"
SCRIPT = 'local t=0; while(true){ print("BOTPOS " + t + " " + Tux.get_x() + " " + Tux.get_y()); t=t+1; wait(0.1); }'


def end_x(level_text: str) -> float | None:
    """x of the endsequence trigger in the first sector that has one."""
    m = re.search(r'\(sequencetrigger\s*\(sequence "endsequence"\)(?:\s*\([^()]*\))*?\s*\(x ([0-9.]+)\)', level_text)
    return float(m.group(1)) if m else None


def instrument(level: Path, out: Path) -> float | None:
    s = level.read_text(encoding="utf-8")
    s = s.replace('    (name "main")\n', '    (name "main")\n    (init-script "' + SCRIPT.replace('"', '\\"') + '")\n', 1)
    out.write_text(s, encoding="utf-8")
    return end_x(s)


class Game:
    def __init__(self, display: str = ":91"):
        self.tmp = Path(tempfile.mkdtemp(prefix="stx-"))
        self.env = dict(os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy", HOME=str(self.tmp))
        self.xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "800x600x24"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.5)
        self.proc, self.pos, self.deaths, self.goal = None, None, 0, None

    def key(self, *a: str) -> None:
        subprocess.run(["xdotool", *a], env=self.env, check=False, timeout=10)

    def open(self, level: Path) -> None:
        lv = self.tmp / "level.stl"
        self.goal = instrument(level, lv)
        self.proc = subprocess.Popen([SUPERTUX, "--userdir", str(self.tmp / "u"), "--window", "--geometry", "800x600",
                                      "--renderer", "sdl", "--disable-sound", "--disable-music", str(lv)],
                                     env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # fmt: skip
        threading.Thread(target=self._read, daemon=True).start()
        for _ in range(30):
            time.sleep(1)
            w = subprocess.run(["xdotool", "search", "--class", "supertux"], env=self.env,
                               capture_output=True, text=True).stdout.split()  # fmt: skip
            if w:
                time.sleep(2)
                self.key("windowfocus", w[-1])
                break
        while self.pos is None:  # past the title card until the script reports
            self.key("key", "Return")
            time.sleep(1)

    def _read(self) -> None:
        for line in self.proc.stdout:
            if "BOTPOS" in line:
                t, x, y = line.split("BOTPOS", 1)[1].split()
                if int(t) == 0 and self.pos is not None and self.pos[0] > 0:
                    self.deaths += 1
                self.pos = (int(t), float(x), float(y))

    def finished(self) -> bool:
        return self.goal is not None and self.pos is not None and self.pos[1] >= self.goal

    def close(self) -> None:
        if self.proc:
            self.proc.kill()
        self.xvfb.terminate()
        shutil.rmtree(self.tmp, ignore_errors=True)


def probe(level: Path, seconds: float) -> dict:
    """Hold right and jump every second: shows that keys move Tux and that position, deaths and goal are read."""
    g = Game()
    try:
        g.open(level)
        t0, best = time.time(), 0.0
        g.key("keydown", "Right")
        while time.time() - t0 < seconds and not g.finished():
            g.key("key", "--delay", "250", "space")
            time.sleep(0.75)
            best = max(best, g.pos[1])
        g.key("keyup", "Right")
        return {"level": level.stem, "goal_x": g.goal, "best_x": best, "deaths": g.deaths,
                "finished": g.finished(), "seconds": round(time.time() - t0, 1)}  # fmt: skip
    finally:
        g.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe"])
    ap.add_argument("level")
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    print(json.dumps(probe(Path(a.level), a.seconds)))
