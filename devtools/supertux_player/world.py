"""One running SuperTux without a window. The AI sees blocks and enemies around Tux."""

import os
import subprocess
import tempfile

import numpy as np

from .build import DATA, PROGRAM, ROOT
from .levels import path

ROWS, COLS, TICKS = 18, 24, 4  # 16 choices each second
LEFT, RIGHT, JUMP, RUN, DOWN, UP = 1, 2, 4, 8, 16, 32
MOVES = (0, RIGHT, RIGHT | RUN, RIGHT | JUMP, RIGHT | RUN | JUMP, JUMP, LEFT, LEFT | JUMP, DOWN)
FOES, EACH = 10, 9  # of each enemy: place, speed, spikes, size, kind, number
SIZE = 4 * (12 + EACH * FOES) + 3 * ROWS * COLS
FACTS = (
    "state x y vx vy ground big swim fx fy goal to_go".split()
)  # state: 1 finished, -1 lost


class World:
    def __init__(self):
        self.home = tempfile.TemporaryDirectory(prefix="tux-", ignore_cleanup_errors=True)
        env = dict(os.environ, TUX_AGENT="1", SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env["TUX_LEVELS"] = str(ROOT / "made")
        args = [PROGRAM, "--datadir", DATA, "--userdir", self.home.name, "--renderer", "null"]
        self.proc = subprocess.Popen(
            [*map(str, args), "--disable-sound", "--disable-music"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        )  # fmt: skip

    def _ask(self, line):
        self.proc.stdin.write(line.encode())
        self.proc.stdin.flush()
        data = self.proc.stdout.read(SIZE)
        if len(data) != SIZE:
            raise RuntimeError("SuperTux stopped")
        row = np.frombuffer(data, np.float32, count=12 + EACH * FOES)
        facts = dict(zip(FACTS, row[:12].tolist()), foes=row[12:].reshape(FOES, EACH))
        return facts, np.frombuffer(data, np.uint8, offset=row.nbytes).reshape(3, ROWS, COLS)

    def load(self, name, seed=0, at=(0, 0)):
        return self._ask(f"L {seed} {at[0]} {at[1]} {path(name)}\n")

    def act(self, buttons, ticks=TICKS):
        return self._ask(f"A {buttons} {ticks}\n")

    def again(self, seed, at=(0, 0)):
        """Other luck, and maybe another place to start, without loading the level again."""
        return self._ask(f"R {seed} {at[0]} {at[1]}\n")

    def save(self):
        """Remember this moment. Works several times; back() returns to the newest one."""
        return self._ask("S\n")

    def back(self):
        return self._ask("B\n")

    def close(self):
        self.proc.stdin.close()  # copies of the game that wait for orders end too
        self.proc.kill()
        self.proc.wait()
        self.home.cleanup()
