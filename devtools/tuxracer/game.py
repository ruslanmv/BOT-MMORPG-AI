"""Extreme Tux Racer on a private virtual screen, played with real key presses (dev only; docs/tux-racer-task.md).

The player gets ``shot()`` (the game picture) and ``hold()`` (the keys). Needs ``extremetuxracer`` from the system.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import numpy as np

COURSES = Path("/usr/share/games/etr/courses/default")
SIZE = (640, 360)
KEYS = {"left": "Left", "right": "Right", "forward": "Up", "brake": "Down"}


def order() -> list:
    """The courses in the order of the game's own menu."""
    text = (COURSES / "courses.lst").read_text(errors="replace")
    return [part.split("[dir]")[1].split("[")[0].strip() for part in text.split("\n") if "[dir]" in part and not part.startswith("#")]  # fmt: skip


class Tux:
    def __init__(self, display=":81", size=SIZE):
        self.display, self.size, self.down = display, size, set()
        self.game = self.screen = None

    def __enter__(self):
        w, h = self.size
        self.screen = subprocess.Popen(["Xvfb", self.display, "-screen", "0", f"{w}x{h}x24", "-nolisten", "tcp"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(0.8)
        # no sound card: without the silent driver the game writes errors without end
        env = {**os.environ, "DISPLAY": self.display, "LIBGL_ALWAYS_SOFTWARE": "1", "ALSOFT_DRIVERS": "null"}  # fmt: skip
        self.game = subprocess.Popen(["/usr/games/etr"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        import mss
        from Xlib import XK, X, display

        self.X, self.XK, self.d = X, XK, display.Display(self.display)
        self.sct = mss.mss(display=self.display)
        self.box = {"left": 0, "top": 0, "width": w, "height": h}
        t = time.time()
        while self.shot().max() < 40:  # black until the first menu is drawn
            if time.time() - t > 20:
                raise RuntimeError("the game drew nothing in 20 seconds")
            time.sleep(0.2)
        time.sleep(1.5)
        return self

    def __exit__(self, *_):
        for p in (self.game, self.screen):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(4)
                except subprocess.TimeoutExpired:
                    p.kill()

    def shot(self) -> np.ndarray:
        im = self.sct.grab(self.box)
        return np.frombuffer(im.rgb, np.uint8).reshape(im.height, im.width, 3)

    def _key(self, name, press):
        from Xlib.ext import xtest

        code = self.d.keysym_to_keycode(self.XK.string_to_keysym(name))
        xtest.fake_input(self.d, self.X.KeyPress if press else self.X.KeyRelease, code)
        self.d.sync()

    def tap(self, name, wait=0.12):
        self._key(name, True)
        time.sleep(0.04)
        self._key(name, False)
        time.sleep(wait)

    def hold(self, *names):
        """Exactly these of left, right, forward, brake are down from now on."""
        for n in self.down - set(names):
            self._key(KEYS[n], False)
        for n in set(names) - self.down:
            self._key(KEYS[n], True)
        self.down = set(names)
