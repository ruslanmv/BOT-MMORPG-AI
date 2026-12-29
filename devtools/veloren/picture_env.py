"""Our patched Veloren client as a practice window: a picture comes out, keys and mouse turns go in (dev only).

    with Window(port, "w1") as w:           # our own offline server must run on 127.0.0.1:port
        f = w.next()                        # f.picture (90, 160, 3), f.pos, f.heading, f.teacher
        w.send(w=True, yaw=0.1)

`Teacher` turns the path finder's next step into the keys and the mouse turn a person would use. It may look at
positions; the network that is tested never does (docs/veloren-picture-walk-task.md).
"""

from __future__ import annotations

import json
import math
import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

GAME = Path(os.environ.get("BOTMMO_VELOREN", "E:/Veloren/weekly-2026-12-18"))
CLIENT = Path(os.environ.get("BOTMMO_VELOREN_PILOT", "H:/botmmo/veloren-target/no_overflow/veloren-voxygen.exe"))  # fmt: skip
TURN_MAX = (
    0.25  # radians per picture, a quick but human mouse move at ten pictures a second
)


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def heading(x: float, y: float) -> float:
    """0 = +y, growing towards +x: the camera's own angle, so a positive mouse turn makes it grow."""
    return math.atan2(x, y)


@dataclass
class Frame:
    picture: object
    pos: tuple
    heading: float
    teacher: tuple | None
    speed: float
    dead: bool
    tick: int
    ground: str | None = None


def read_frame(stream) -> Frame | None:
    """The next picture from the client's stdout; other lines it prints are skipped. None at the end."""
    import numpy as np

    while line := stream.readline():
        if not line.startswith(b'{"'):
            continue
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("t") != "frame":
            continue
        raw = stream.read(m["bytes"])
        if len(raw) < m["bytes"]:
            return None
        shape = (256, 448, 3) if "ground" in m else (90, 160, 3)
        pic = np.frombuffer(raw, np.uint8).reshape(shape)
        return Frame(pic, tuple(m["pos"]), heading(*m["fwd"]), tuple(m["teacher"]) if m["teacher"] else None,
                     math.hypot(*m["vel"][:2]), bool(m["dead"]), int(m["tick"]), m.get("ground"))  # fmt: skip
    return None


class Window:
    def __init__(
        self,
        port: int,
        name: str,
        home: Path,
        log: Path | None = None,
        show: bool = False,
        ground: bool = False,
    ):
        home = Path(home)
        home.mkdir(parents=True, exist_ok=True)
        cfg = home / "voxygen" / "settings.ron"
        if not cfg.exists():  # no sound on the owner's PC, and no first-start page
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text("(audio: (output: Off), show_disclaimer: false)\n", encoding="utf-8")  # fmt: skip
        env = dict(os.environ, VELOREN_PILOT=f"127.0.0.1:{int(port)}", VELOREN_PILOT_NAME=name, RUST_LOG="warn",
                   VELOREN_ASSETS=str(GAME / "assets"), VELOREN_USERDATA=str(home))  # fmt: skip
        env.pop("VELOREN_PILOT_GROUND", None)
        if ground:
            env["VELOREN_PILOT_GROUND"] = "1"
        if show:
            env["VELOREN_PILOT_SHOW"] = "1"
        self.err = open(log, "wb") if log else subprocess.DEVNULL
        self.proc = subprocess.Popen(
            [str(CLIENT)],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.err,
            cwd=home,
        )
        self.frames: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        while (f := read_frame(self.proc.stdout)) is not None:
            self.frames.put(f)
        self.frames.put(None)

    def next(self, timeout: float = 10.0) -> Frame | None:
        """The newest picture (older ones that were not read in time are dropped); None: gone or too slow."""
        try:
            f = self.frames.get(timeout=timeout)
            while f is not None and not self.frames.empty():
                f = self.frames.get_nowait()
            return f
        except queue.Empty:
            return None

    def send(self, **cmd) -> None:
        try:
            self.proc.stdin.write((json.dumps(cmd) + "\n").encode())
            self.proc.stdin.flush()
        except OSError:
            pass  # next() reports that the window is gone

    def close(self) -> None:
        self.send(quit=True)
        try:
            self.proc.wait(8)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if self.err is not subprocess.DEVNULL:
            self.err.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


@dataclass
class Act:
    w: bool = False
    jump: bool = False
    yaw: float = 0.0


class Teacher:
    """Turn towards the path finder's step with the mouse, hold W when roughly facing it, jump where it climbs."""

    def act(self, f: Frame) -> Act | None:
        if f.teacher is None or math.hypot(f.teacher[0], f.teacher[1]) < 1e-3:
            return None
        off = wrap(heading(f.teacher[0], f.teacher[1]) - f.heading)
        return Act(abs(off) < 1.0, f.teacher[2] > 0.6, max(-TURN_MAX, min(TURN_MAX, 0.5 * off)))  # fmt: skip


def wait_until_in_game(w: Window, seconds: float = 120) -> Frame | None:
    end = time.time() + seconds
    while time.time() < end:
        if (f := w.next(5)) is not None:
            return f
        if w.proc.poll() is not None:
            return None
    return None
