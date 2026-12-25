"""Play any Linux game on a private virtual screen: the picture out, real keys and a real mouse in (dev only).

The general half of devtools/luanti_wood/game.py, for a new game. It knows nothing about the game: no memory, no files,
no network. A game that needs a world, settings or a labelling door gets them in its own game.py (see the guide,
docs/first-person-ai-kit.md).

    with Screen(["/usr/games/xonotic-sdl", "-window"], window="Xonotic", size=(640, 360)) as g:
        picture = g.shot(); g.key_down("w"); g.mouse(40, 0)

Only for games on our own computer whose rules allow bots: never on other people's servers without their OK.
Needs Xvfb, python-xlib, mss and numpy.
"""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import time

import numpy as np


class Screen:
    def __init__(
        self,
        command,
        window: str,
        *,
        size=(640, 360),
        display=":140",
        wait=60,
        env=None,
    ):
        self.command, self.window, self.size = list(command), window.lower(), size
        self.display, self.wait, self.env = display, wait, dict(env or {})
        self.game = self.xvfb = None

    # -- start / stop ---------------------------------------------------------------------------------------------
    def start(self):
        import mss
        from Xlib import XK, X
        from Xlib import display as xd

        w, h = self.size
        self.xvfb = subprocess.Popen(["Xvfb", self.display, "-screen", "0", f"{w}x{h}x24", "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.0)
        if self.xvfb.poll() is not None:
            raise RuntimeError(f"no screen {self.display}: is it in use already?")
        env = {**os.environ, "DISPLAY": self.display, "LIBGL_ALWAYS_SOFTWARE": "1", **self.env}  # fmt: skip
        self.log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False)
        self.game = subprocess.Popen(self.command, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)  # fmt: skip
        self.X, self.XK, self.d = X, XK, xd.Display(self.display)
        # the mouse has its own line: python-xlib connections are not thread-safe
        self.dm = xd.Display(self.display)
        t = time.time()
        while (win := self._find(self.d.screen().root)) is None:
            if self.game.poll() is not None:
                raise RuntimeError(f"the game stopped, see {self.log.name}")
            if time.time() - t > self.wait:
                raise RuntimeError(f"no window named {self.window!r}, see {self.log.name}")  # fmt: skip
            time.sleep(0.3)
        self.win = win
        self.release_all()
        win.set_input_focus(X.RevertToParent, X.CurrentTime)
        self.d.sync()
        self.sct = mss.mss(display=self.display)
        self.box = {"left": 0, "top": 0, "width": w, "height": h}
        return self

    def _find(self, win):
        try:
            if self.window in str(win.get_wm_name() or "").lower():
                return win
            children = win.query_tree().children
        except Exception:  # noqa: BLE001 -- a window that has just closed
            return None
        return next((r for c in children if (r := self._find(c)) is not None), None)

    def close(self):
        """Stops only what this object started."""
        for p, group in ((self.game, True), (self.xvfb, False)):
            if p is None or p.poll() is not None:
                continue
            try:
                os.killpg(p.pid, signal.SIGTERM) if group else p.terminate()
                p.wait(10)
            except (ProcessLookupError, subprocess.TimeoutExpired, OSError):
                p.kill()

    def __enter__(self):
        try:
            return self.start()
        except BaseException:
            self.close()
            raise

    def __exit__(self, *_):
        self.close()

    # -- eyes ------------------------------------------------------------------------------------------------------
    def shot(self) -> np.ndarray:
        """The game picture, RGB uint8."""
        im = self.sct.grab(self.box)
        return np.frombuffer(im.rgb, np.uint8).reshape(im.height, im.width, 3)

    # -- hands -----------------------------------------------------------------------------------------------------
    def _send(self, line, kind, detail=0, **kw):
        from Xlib.ext import xtest

        xtest.fake_input(line, kind, detail, **kw)
        line.sync()

    def _code(self, name):
        return self.d.keysym_to_keycode(self.XK.string_to_keysym(name))

    def key_down(self, name):
        self._send(self.d, self.X.KeyPress, self._code(name))

    def key_up(self, name):
        self._send(self.d, self.X.KeyRelease, self._code(name))

    def tap(self, name, seconds=0.08):
        self.key_down(name)
        time.sleep(seconds)
        self.key_up(name)

    def button(self, n, press):
        self._send(self.d, self.X.ButtonPress if press else self.X.ButtonRelease, n)

    def mouse(self, dx, dy):
        """Move the mouse by (dx, dy) pixels (only one thread may call this)."""
        self._send(self.dm, self.X.MotionNotify, 1, x=int(dx), y=int(dy))

    def mouse_taken(self) -> bool:
        """Most first-person games put the pointer back to the middle once they have read a move: wait for this before
        the next move, or moves get lost (check it in your game first)."""
        q = self.dm.screen().root.query_pointer()
        return q.root_x == self.size[0] // 2 and q.root_y == self.size[1] // 2

    def release_all(self):
        """No key or button may still be down from an earlier game on this screen."""
        for i, byte in enumerate(self.d.query_keymap()):
            for bit in range(8):
                if byte >> bit & 1:
                    self._send(self.d, self.X.KeyRelease, i * 8 + bit)
        for b in (1, 2, 3):
            self._send(self.d, self.X.ButtonRelease, b)
