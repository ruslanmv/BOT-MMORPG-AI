"""SuperTux 0.6.3 as a play world: keys in, the game's own Tux position out (feasibility, 2026-12-29).

A copy of a level gets one init-script that prints Tux's position every 0.05 s of game time to stdout
(``BOTPOS <sector> <tick> <x> <y>``), one printer per sector. The tick restarts at 0 in the same sector when the
level restarts (Tux died). The level counts as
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
SCRIPT = 'local t=0; while(true){ print("BOTPOS SECTOR " + t + " " + Tux.get_x() + " " + Tux.get_y()); t=t+1; wait(0.05); }'


def sectors(level_text: str) -> list[tuple[str, str]]:
    """(name, text) of every top-level sector block."""
    parts = level_text.split("\n  (sector\n")
    out = []
    for body in parts[1:]:
        m = re.search(r'^    \(name "([^"]+)"\)', body, re.M)
        out.append((m.group(1) if m else "main", body))
    return out


def end_x(level_text: str) -> float | None:
    """x of the endsequence trigger (first one in the file)."""
    g = goal(level_text)
    return g[1] if g else None


def goal(level_text: str) -> tuple[str, float] | None:
    """(sector, x) of the level's own endsequence trigger."""
    for name, body in sectors(level_text):
        m = re.search(
            r'\(sequencetrigger\s*\(sequence "endsequence"\)(?:\s*\([^()]*\))*?\s*\(x ([0-9.]+)\)',
            body,
        )
        if m:
            return name, float(m.group(1))
    return None


def instrument(level: Path, out: Path) -> tuple[str, float] | None:
    """Copy the level with one position printer per sector (appended to an existing init-script)."""
    s = level.read_text(encoding="utf-8")
    head, *bodies = s.split("\n  (sector\n")
    new = []
    for (name, _), body in zip(sectors(s), bodies):
        scr = SCRIPT.replace("SECTOR", name).replace('"', '\\"')
        m = re.search(r'^    \(init-script "', body, re.M)
        if m:  # the level's own script runs first, ours after it
            end = body.index('")', m.end())
            body = body[:end] + ";\n" + scr + body[end:]
        else:
            body = f'    (init-script "{scr}")\n' + body
        new.append(body)
    out.write_text("\n  (sector\n".join([head, *new]), encoding="utf-8")
    return goal(s)


class Game:
    def __init__(self, display: str = ":91"):
        self.tmp = Path(tempfile.mkdtemp(prefix="stx-"))
        self.env = dict(
            os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy", HOME=str(self.tmp)
        )
        self.xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "800x600x24"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.5)
        self.proc, self.pos, self.deaths, self.goal, self.death_at = (
            None,
            None,
            0,
            None,
            [],
        )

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
                sec, t, x, y = line.split("BOTPOS", 1)[1].split()
                if int(t) == 0 and self.pos is not None and self.pos[3] == sec:
                    self.deaths += 1  # the script restarted in the same sector: the level restarted
                    self.death_at.append([sec, round(self.pos[1]), round(self.pos[2])])
                self.pos = (int(t), float(x), float(y), sec)

    def finished(self) -> bool:
        return (
            self.goal is not None
            and self.pos is not None
            and self.pos[3] == self.goal[0]
            and self.pos[1] >= self.goal[1]
        )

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
