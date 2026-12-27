"""The game window: which window is in front, where it is, and its picture. Nothing else on the screen is ever looked at.

Used by "I'm the teacher" (record) and ▶ Play my game, with the same code for both, so the AI sees in the game exactly
what it saw while learning:

* the picture is the inside of the game window (no title bar, no other windows, any monitor, any size);
* when another window is in front there is no picture at all: no chat app, no browser, no password is recorded;
* a black or frozen picture is reported in plain words (exclusive full screen hides the picture from every recorder).

Only the window's title, class and place are read, from the desktop. No game process is opened, no memory is read.
"""

from __future__ import annotations

import platform
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

SIZE = (160, 90)  # what the AI sees: width, height
APP_TITLES = (
    "bot-mmorpg-ai",
    "bot mmorpg ai",
)  # our own window: never the player's game
DESKTOP_CLASSES = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd", "xamlexplorerhostislandwindow",
                   "windows.ui.core.corewindow", "multitaskingviewframe", "foregroundstaging"}  # fmt: skip
BLACK_HELP = (
    "The app gets a black picture from your game. In the game's video settings choose “Borderless window” "
    "(or “Windowed”) instead of “Fullscreen”, then start again."
)
FROZEN_HELP = (
    "The picture of your game doesn't change. In the game's video settings choose “Borderless window” "
    "(or “Windowed”) instead of “Fullscreen”, then start again."
)


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    cls: str
    rect: Tuple[int, int, int, int]  # inside of the window on the screen: left, top, right, bottom (right/bottom excluded)  # fmt: skip

    @property
    def usable(self) -> bool:
        left, top, right, bottom = self.rect
        return right - left >= 64 and bottom - top >= 36

    @property
    def is_app(self) -> bool:
        return self.title.strip().lower().startswith(APP_TITLES)

    @property
    def is_desktop(self) -> bool:
        return self.cls.lower() in DESKTOP_CLASSES or not self.title.strip()

    def key(self) -> Dict[str, str]:
        """What is saved to find this game again."""
        return {"title": self.title, "class": self.cls}


def _words(title: str) -> str:
    """The title without what changes: numbers, versions, FPS counters."""
    return re.sub(r"[\W\d_]+", " ", title.lower()).strip()


BROWSERS = {
    "chrome_widgetwin_1",
    "mozillawindowclass",
}  # also Discord and most chat apps


def same_game(win: Optional[Window], saved: Dict[str, str]) -> bool:
    """Is this the window the AI was taught in? Same kind of window and the same name (numbers may change).
    With ``contains`` (a name typed by the player): any window with that text, but not a browser or chat window."""
    if win is None or win.is_app:
        return False
    if saved.get("contains"):
        return (
            saved["title"].lower() in win.title.lower()
            and win.cls.lower() not in BROWSERS
        )
    a, b = _words(win.title), _words(saved.get("title", ""))
    if saved.get("class") and win.cls != saved["class"]:
        return False
    if not b:
        return win.title.strip() == saved.get("title", "").strip()
    if a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))):
        return True
    # "Elder Tale - Amberfall" and "Elder Tale - Blackstone": the same game in another place
    start = " ".join(os.path.commonprefix([a.split(), b.split()]))
    return bool(saved.get("class")) and len(start) >= max(4, 0.4 * min(len(a), len(b)))


# --------------------------------------------------------------------------- Windows


def _user32():
    import ctypes
    from ctypes import wintypes as wt

    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetForegroundWindow.restype = wt.HWND
    for name in (
        "GetWindowTextLengthW",
        "IsIconic",
        "IsWindow",
        "SetForegroundWindow",
    ):
        getattr(u, name).argtypes = [wt.HWND]
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    return u


def _win_info(u, hwnd) -> Optional[Window]:
    import ctypes
    from ctypes import wintypes as wt

    if not hwnd or u.IsIconic(hwnd):
        return None
    n = u.GetWindowTextLengthW(hwnd)
    title, cls = ctypes.create_unicode_buffer(n + 1), ctypes.create_unicode_buffer(257)
    u.GetWindowTextW(hwnd, title, n + 1)
    u.GetClassNameW(hwnd, cls, 256)
    r, p = wt.RECT(), wt.POINT(0, 0)
    if not u.GetClientRect(hwnd, ctypes.byref(r)) or not u.ClientToScreen(
        hwnd, ctypes.byref(p)
    ):
        return None
    return Window(int(hwnd), title.value, cls.value, (p.x, p.y, p.x + r.right, p.y + r.bottom))  # fmt: skip


# --------------------------------------------------------------------------- Linux (X11)


class _X11:
    """One connection, reused: a look costs about a millisecond instead of starting a program each time."""

    _one: Optional["_X11"] = None

    @classmethod
    def get(cls) -> "_X11":
        if cls._one is None:
            cls._one = cls()
        return cls._one

    def __init__(self) -> None:
        from Xlib.display import Display

        self.d = Display()
        self.root = self.d.screen().root
        self.active = self.d.intern_atom("_NET_ACTIVE_WINDOW")
        self.net_name = self.d.intern_atom("_NET_WM_NAME")

    def _name(self, w) -> str:
        p = w.get_full_property(self.net_name, 0)
        v = p.value if p else (w.get_wm_name() or "")
        return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)

    def front(self) -> Optional[Window]:
        from Xlib import X

        p = self.root.get_full_property(self.active, X.AnyPropertyType)
        w = self.d.create_resource_object("window", p.value[0]) if p and p.value and p.value[0] else None  # fmt: skip
        if w is None:  # no window manager: the window with the keyboard
            w = self.d.get_input_focus().focus
            if isinstance(w, int):
                return None
        for _ in range(8):  # a toolkit's focus window may be a nameless child
            if w.id == self.root.id:
                return None
            title = self._name(w)
            if title:
                g, at = w.get_geometry(), w.translate_coords(self.root, 0, 0)
                cls = w.get_wm_class()
                x, y = -at.x, -at.y
                return Window(int(w.id), title, cls[1] if cls else "", (x, y, x + g.width, y + g.height))  # fmt: skip
            w = w.query_tree().parent
            if not w:
                return None
        return None


def front() -> Optional[Window]:
    """The window in front, or None if it can't be known (then nothing is recorded and no key is pressed)."""
    try:
        if platform.system() == "Windows":
            u = _user32()
            return _win_info(u, u.GetForegroundWindow())
        if platform.system() == "Linux":
            return _X11.get().front()
    except Exception:  # noqa: BLE001 - e.g. the window closed while we looked
        _X11._one = None
    return None


def describe(title: str, limit: int = 60) -> str:
    t = " ".join(str(title).split())
    return t if len(t) <= limit else t[: limit - 1] + "…"


# --------------------------------------------------------------------------- the picture


def small_picture(img: Any, size: Tuple[int, int] = SIZE):
    """What the AI sees. Recording and playing both use exactly this function."""
    import numpy as np

    img = np.ascontiguousarray(img)
    if img.dtype != np.uint8:
        img = img.astype(np.uint8)
    if img.ndim == 3 and img.shape[2] == 4:
        img = np.ascontiguousarray(img[..., :3])
    if img.shape[1] == size[0] and img.shape[0] == size[1]:
        return img.copy()
    try:
        import cv2

        return cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    except ImportError:
        from PIL import Image

        return np.asarray(Image.fromarray(img).convert("RGB").resize(size, Image.BOX))


class Grabber:
    """Takes the picture of a part of the screen; keeps its screen connection open (much faster than reopening)."""

    def __init__(self) -> None:
        self._sct = None

    def __call__(self, rect: Tuple[int, int, int, int]):
        import numpy as np

        left, top, right, bottom = rect
        if platform.system() == "Windows":
            from bot_mmorpg.scripts.grabscreen import (
                grab_screen,  # GDI with an mss fallback
            )

            return np.asarray(grab_screen(region=(left, top, right - 1, bottom - 1)))[..., :3]  # fmt: skip
        import mss

        if self._sct is None:
            self._sct = mss.mss()
        shot = self._sct.grab({"left": left, "top": top, "width": right - left, "height": bottom - top})  # fmt: skip
        a = np.frombuffer(shot.bgra, np.uint8).reshape(shot.height, shot.width, 4)
        return a[..., 2::-1]

    def close(self) -> None:
        if self._sct is not None:
            self._sct.close()
            self._sct = None


@dataclass
class View:
    image: Any  # SIZE picture, RGB
    window: Window


class GameEyes:
    """Looks at one game window, only while it is in front. ``why`` says in plain words why there is no picture."""

    def __init__(
        self,
        saved: Optional[Dict[str, str]] = None,
        find_front: Callable[[], Optional[Window]] = front,
        grab: Optional[Callable[[Tuple[int, int, int, int]], Any]] = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.saved = dict(saved or {})
        self._front, self._clock = find_front, clock
        self._grab = grab or Grabber()
        self.window: Optional[Window] = None  # the game, once seen
        self.why = "waiting for your game window"
        self.alive = False  # the picture has moved at least once: capturing this game works  # fmt: skip
        self._black_since: Optional[float] = None
        self._same_since: Optional[float] = None
        self._last = None
        self.full = None  # the last picture in full size (reading a health bar)

    def _is_game(self, w: Optional[Window]) -> bool:
        if w is None or w.is_app or w.is_desktop or not w.usable:
            return False
        if self.window is not None and w.handle == self.window.handle:
            return True  # the same window, whatever its title says now
        return same_game(w, self.saved) if self.saved else self.window is None

    def in_front(self) -> Optional[Window]:
        """The game window if it is in front. The first real window becomes "the game" when none was saved."""
        w = self._front()
        if self._is_game(w):
            self.window = w
            if not self.saved:
                self.saved = w.key()
            self.why = ""
            return w
        name = describe(self.saved.get("title", "")) if self.saved else ""
        self.why = f"click your game window ({name})" if name else "click your game window"  # fmt: skip
        return None

    def look(self) -> Optional[View]:
        w = self.in_front()
        if w is None:
            self._black_since = self._same_since = self._last = None
            return None
        full = self._grab(w.rect)
        if full is None or getattr(full, "size", 0) == 0:
            self.why = "no picture from your game window"
            return None
        self.full = full
        img = small_picture(full)
        self._watch(img)
        return View(img, w)

    # -- picture health
    def _watch(self, img) -> None:
        import numpy as np

        now = self._clock()
        black = float(img.mean()) < 3.0
        if black:
            self._black_since = now if self._black_since is None else self._black_since
        else:
            self._black_since = None
        if self._last is not None and np.array_equal(img, self._last):
            self._same_since = now if self._same_since is None else self._same_since
        else:
            self._same_since = None
            self.alive = self.alive or (self._last is not None and not black)
        self._last = img

    def problem(
        self, black_after: float = 5.0, frozen_after: float = 20.0
    ) -> Optional[str]:
        """A lasting picture problem in plain words, or None. Short black or still moments (loading) are fine, and
        once the picture has moved (``alive``) a long one is a menu or a loading screen, not a broken capture."""
        now = self._clock()
        if self._black_since is not None and now - self._black_since >= black_after:
            return BLACK_HELP
        if self._same_since is not None and now - self._same_since >= frozen_after:
            return FROZEN_HELP
        return None

    def close(self) -> None:
        c = getattr(self._grab, "close", None)
        if callable(c):
            c()


def open_windows(limit: int = 40) -> List[Dict[str, str]]:
    """Titles of the open windows (Windows only), so a player can pick the game instead of typing its name."""
    if platform.system() != "Windows":
        return []
    import ctypes
    from ctypes import wintypes as wt

    u, out = _user32(), []
    u.IsWindowVisible.argtypes = [wt.HWND]
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def one(hwnd, _):
        if u.IsWindowVisible(hwnd):
            w = _win_info(u, hwnd)
            if w and w.usable and not w.is_app and not w.is_desktop:
                out.append(w.key())
        return len(out) < limit

    u.EnumWindows.argtypes = [proto, wt.LPARAM]
    u.EnumWindows(proto(one), 0)
    return out
