"""Lesson recorder for the Flare quest (docs/flare-quest-v2.md): pictures of the game window + what the teacher did.

Pictures are taken only while the developer console is closed (during key holds and just before clicks); the dev
crosshair at the screen centre is masked (same mask at play time), so nothing a normal player doesn't see is learned.
Labels (one per picture): "none", one of 8 directions ("s", "s+d", ...), or "click_<col>_<row>" on an 8x6 grid.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

GRID = (8, 6)
SIZE = (160, 120)
# the small dev crosshair at the hero (640x480 window); the hero itself stays visible
MASK = (312, 232, 328, 248)
DIRS = ["s", "s+d", "s+a", "w", "w+a", "w+d", "d", "a"]
# "interact" = click the spot just in front of the hero (where a person you face stands); "converse" = open "Talk"
# and click through the lines. The student decides WHEN to do each; the clicks themselves are fixed UI positions.
INTERACT_XY, TALK_XY, NEXT_XY = (320, 180), (52, 383), (614, 362)
CLASSES = ["none", *DIRS, "interact", "converse"]


def grab(fl) -> Image.Image:
    import mss

    with mss.mss(display=fl.display) as m:
        raw = m.grab(
            {"left": fl.origin[0], "top": fl.origin[1], "width": 640, "height": 480}
        )
    img = Image.frombytes("RGB", raw.size, raw.rgb)
    return mask(img)


def mask(img: Image.Image) -> Image.Image:
    a = np.asarray(img).copy()
    sx, sy = img.size[0] / 640, img.size[1] / 480
    a[int(MASK[1] * sy) : int(MASK[3] * sy), int(MASK[0] * sx) : int(MASK[2] * sx)] = 0
    return Image.fromarray(a)


def click_class(x: int, y: int) -> str:
    return f"click_{min(GRID[0] - 1, x * GRID[0] // 640)}_{min(GRID[1] - 1, y * GRID[1] // 480)}"


def cell_center(name: str):
    c, r = map(int, name.split("_")[1:])
    return int((c + 0.5) * 640 / GRID[0]), int((r + 0.5) * 480 / GRID[1])


class Recorder:
    def __init__(self, fl, out: Path, fps: float = 10.0):
        self.fl, self.out, self.period, self.n = fl, Path(out), 1.0 / fps, 0
        self.out.mkdir(parents=True, exist_ok=True)
        self.truth = open(self.out / "truth.jsonl", "a")

    def save(self, img: Image.Image, label: str, **extra) -> None:
        name = f"frame_{self.n:06d}.png"
        img.resize(SIZE).save(self.out / name)
        self.truth.write(
            json.dumps(
                {"frame": name, "scene": label, "t": round(time.time(), 2), **extra}
            )
            + "\n"
        )
        self.truth.flush()
        self.n += 1

    def during(self, seconds: float, label: str) -> None:
        end = time.time() + seconds
        while time.time() < end:
            t0 = time.time()
            self.save(grab(self.fl), label)
            time.sleep(max(0.0, self.period - (time.time() - t0)))

    def dwell(self, label: str, seconds: float = 1.0) -> None:
        """The teacher pauses a moment before an action, so the lesson has ~10 pictures of 'now do this'."""
        self.during(seconds, label)

    def click(self, x: int, y: int) -> None:
        """Record the picture just before a click, labelled with its grid cell, then click."""
        self.save(grab(self.fl), click_class(x, y), click=[x, y])
        self.fl._x(
            "mousemove",
            str(self.fl.origin[0] + x),
            str(self.fl.origin[1] + y),
            "click",
            "1",
        )


def converse(fl) -> None:
    """Open "Talk" in the person's menu and click through the lines (fixed UI positions)."""
    for xy, wait in [(TALK_XY, 1.2)] + [(NEXT_XY, 0.9)] * 7:
        fl._x(
            "mousemove",
            str(fl.origin[0] + xy[0]),
            str(fl.origin[1] + xy[1]),
            "click",
            "1",
        )
        time.sleep(wait)


INTERACT_SWEEP = [
    (0, 0),
    (16, 8),
    (-16, 8),
    (16, -8),
    (-16, -8),
    (0, 16),
    (32, 0),
    (-32, 0),
    (0, -16),
    (32, 16),
    (-32, 16),
]


def dialog_open(fl) -> bool:
    """The conversation window's red close button (top right of the dialogue panel) is on screen."""
    a = np.asarray(grab_raw(fl)).astype(int)
    r, g, _ = a[356:370, 612:626].reshape(-1, 3).mean(0)
    return r > 80 and r > 2 * g


def grab_raw(fl) -> Image.Image:
    import mss

    with mss.mss(display=fl.display) as m:
        raw = m.grab(
            {"left": fl.origin[0], "top": fl.origin[1], "width": 640, "height": 480}
        )
    return Image.frombytes("RGB", raw.size, raw.rgb)


def interact(fl) -> bool:
    """Click the spot just in front of the hero; if no conversation opens, try a few points around it (as a player
    clicks again a little to the side). True when a conversation window is open."""
    for dx, dy in INTERACT_SWEEP:
        x, y = INTERACT_XY[0] + dx, INTERACT_XY[1] + dy
        fl._x("mousemove", str(fl.origin[0] + x), str(fl.origin[1] + y), "click", "1")
        time.sleep(0.9)
        if dialog_open(fl):
            return True
    return False
