"""Keyboard and mouse for "I'm the teacher" and ▶ Play my game: every key, every keyboard language, quick taps too.

The original tabs keep using ``scripts/getkeys.py``, ``scripts/directkeys.py`` and ``scripts/mouse_capture.py``
unchanged. An MMORPG needs more (docs/mmorpg-production-review.md):

* **every key**: 0 - = F1-F12 Shift Ctrl Alt, arrows, the number pad and the side buttons of a gaming mouse. getkeys
  knows letters, 1-9 and Space only, so half of an MMORPG's skills could never be learned;
* **by place, not by letter**: keys are read and pressed by their position (scan code). On a French keyboard the key at
  the W place says Z: the game walks with it, so it is "W" here too, when recording and when playing;
* **no missed taps**: a quick tap lasts about 60 ms and pictures are taken every 100 ms. Everything pressed since the
  last look counts, even if it is already up again;
* **real mouse movement**: while you turn the camera most games hide or hold the cursor, so its position says nothing.
  Windows' Raw Input gives the true movement, and moves are sent as movement (``SendInput``), not as a cursor jump;
* **you or your AI**: our own presses carry a mark, so the player knows when a real person touches the keys.

Only names, times and movement of the inputs are handled here, in memory, and only while a recording or a run is on.
No game memory is read, nothing is hidden from the game, and nothing leaves the PC.
"""

from __future__ import annotations

import platform
import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, FrozenSet, List, Optional, Set, Tuple

# --------------------------------------------------------------------------- key names

_ROWS = [
    (0x02, "1 2 3 4 5 6 7 8 9 0 - ="),
    (0x10, "Q W E R T Y U I O P [ ]"),
    (0x1E, "A S D F G H J K L ; ' `"),
    (0x2B, "\\ Z X C V B N M , . /"),
    (0x3B, "F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 NumLock ScrollLock"),
    (0x47, "Num7 Num8 Num9 Num- Num4 Num5 Num6 Num+ Num1 Num2 Num3 Num0 Num."),
]  # fmt: skip
#: name -> (scan code of its place on a US keyboard, extended key)
SCAN: Dict[str, Tuple[int, bool]] = {
    name: (first + i, False) for first, row in _ROWS for i, name in enumerate(row.split())
}  # fmt: skip
SCAN.update({
    "Escape": (0x01, False), "Backspace": (0x0E, False), "Tab": (0x0F, False), "Enter": (0x1C, False),
    "Ctrl": (0x1D, False), "Shift": (0x2A, False), "Num*": (0x37, False), "Alt": (0x38, False),
    "Space": (0x39, False), "CapsLock": (0x3A, False), "<": (0x56, False), "F11": (0x57, False), "F12": (0x58, False),
    "NumEnter": (0x1C, True), "Num/": (0x35, True), "PrintScreen": (0x37, True), "Home": (0x47, True), "Up": (0x48, True),
    "PageUp": (0x49, True), "Left": (0x4B, True), "Right": (0x4D, True), "End": (0x4F, True), "Down": (0x50, True),
    "PageDown": (0x51, True), "Insert": (0x52, True), "Delete": (0x53, True),
})  # fmt: skip
_BY_SCAN: Dict[Tuple[int, bool], str] = {v: k for k, v in SCAN.items()}
_BY_SCAN.update(
    {(0x36, False): "Shift", (0x1D, True): "Ctrl", (0x38, True): "Alt"}
)  # the right-hand Shift, Ctrl and Alt are the same key for a game
SIDE_BUTTONS = ("Mouse4", "Mouse5")  # a gaming mouse's thumb buttons: learned like keys
KEYS: FrozenSet[str] = frozenset(SCAN) | frozenset(SIDE_BUTTONS)
BUTTONS = ("left", "right", "middle")
#: never learned and never pressed by an AI: they open the chat or a menu, leave the game or change the keyboard
NEVER = frozenset(
    {"Enter", "NumEnter", "/", "Escape", "PrintScreen", "CapsLock", "ScrollLock", "Backspace"}
)  # fmt: skip
MOUSE_ACTIONS = {
    "LMB": "left",
    "RMB": "right",
    "MMB": "middle",
    "ScrollUp": "wheel",
    "ScrollDown": "wheel",
}
#: everything an AI can learn to press, in a fixed order: the "keys" action space of a recording
ACTIONS: Tuple[str, ...] = (
    tuple(k for k in (*SCAN, *SIDE_BUTTONS) if k not in NEVER) + tuple(MOUSE_ACTIONS)
)  # fmt: skip
_UPPER = {k.upper(): k for k in KEYS}
_UPPER.update({" ": "Space", "ESC": "Escape", "CONTROL": "Ctrl", "RETURN": "Enter"})


def key_name(k: str) -> Optional[str]:
    """The one name of a key: 'w' -> 'W', ' ' -> 'Space', 'TAB' -> 'Tab'. None for a key we don't know."""
    return _UPPER.get(str(k).upper())


# --------------------------------------------------------------------------- looking at the inputs


@dataclass
class Look:
    """What happened since the last look."""

    keys: Set[str] = field(default_factory=set)  # down now, or tapped in between
    buttons: Set[str] = field(
        default_factory=set
    )  # left / right / middle, the same way
    typed: List[str] = field(default_factory=list)  # new presses, in order
    dx: int = 0  # true mouse movement (counts)
    dy: int = 0
    wheel: int = 0
    human_keys: Set[str] = field(
        default_factory=set
    )  # keys and buttons a person (not our AI) used
    human_move: int = 0  # how far a person moved the mouse (counts)
    click_at: Optional[Tuple[int, int]] = None  # where the cursor was at the last click

    def actions(self) -> Set[str]:
        """Names of the "keys" action space that were on."""
        on = {k for k in self.keys if k not in NEVER}
        on |= {a for a, b in MOUSE_ACTIONS.items() if b in self.buttons}
        if self.wheel:
            on.add("ScrollUp" if self.wheel > 0 else "ScrollDown")
        return on

    def presses(self) -> Dict[str, int]:
        """New presses per action (a key held down counts once)."""
        out: Dict[str, int] = {}
        names = {b: a for a, b in MOUSE_ACTIONS.items() if b != "wheel"}
        for k in self.typed:
            a = names.get(k, k)
            if a not in NEVER:
                out[a] = out.get(a, 0) + 1
        if self.wheel:
            out["ScrollUp" if self.wheel > 0 else "ScrollDown"] = abs(self.wheel)
        return out

    @property
    def human(self) -> bool:
        return bool(self.human_keys) or self.human_move > 12  # a nudge of the desk is not a takeover  # fmt: skip


class InputWatcher:
    """Collects key and mouse events from a backend thread; ``take()`` gives everything since the last call."""

    def __init__(self, backend: Optional[Callable[["InputWatcher"], object]] = None):
        self._backend_factory = backend or _system_backend
        self._backend: Optional[object] = None
        self._lock = threading.Lock()
        self._down: Dict[str, bool] = {}  # name -> pressed by our own AI?
        self._look = Look()

    # -- life cycle
    def start(self) -> "InputWatcher":
        if self._backend is None:
            self._backend = self._backend_factory(self)
        return self

    def stop(self) -> None:
        b, self._backend = self._backend, None
        if b is not None:
            b.stop()  # type: ignore[attr-defined]
        with self._lock:
            self._down.clear()
            self._look = Look()

    # -- events from the backend (any thread)
    def on_key(self, name: str, down: bool, ours: bool = False) -> None:
        with self._lock:
            if down:
                if name not in self._down:
                    self._look.typed.append(name)
                    self._down[name] = ours
                    if name in BUTTONS:
                        self._look.click_at = self._where()
                self._see(name, ours)
            else:
                self._down.pop(name, None)
                if not ours:
                    self._look.human_keys.add(name)

    on_button = on_key  # left/right/middle go through the same path

    @staticmethod
    def _where() -> Optional[Tuple[int, int]]:
        try:
            return cursor_state()[:2]
        except Exception:  # noqa: BLE001 - no cursor here (tests, no display)
            return None

    def _see(self, name: str, ours: bool) -> None:
        (self._look.buttons if name in BUTTONS else self._look.keys).add(name)
        if not ours:
            self._look.human_keys.add(name)

    def on_move(self, dx: int, dy: int, ours: bool = False) -> None:
        with self._lock:
            self._look.dx += dx
            self._look.dy += dy
            if not ours:
                self._look.human_move += abs(dx) + abs(dy)

    def on_wheel(self, steps: int, ours: bool = False) -> None:
        with self._lock:
            self._look.wheel += steps
            if not ours and steps:
                self._look.human_keys.add("wheel")

    def set_down(self, names: Set[str], ours: Callable[[str], bool]) -> None:
        """For backends that can only see what is down right now."""
        with self._lock:
            before = {n for n in self._down if n not in BUTTONS}
        for n in sorted(names - before):
            self.on_key(n, True, ours(n))
        for n in sorted(before - names):
            self.on_key(n, False, ours(n))

    # -- for the recorder and the player
    def down(self) -> Set[str]:
        with self._lock:
            return set(self._down)

    def take(self) -> Look:
        with self._lock:
            look, self._look = self._look, Look()
            for name, ours in self._down.items():  # still down: also part of the next look  # fmt: skip
                self._see(name, ours)
                (look.buttons if name in BUTTONS else look.keys).add(name)
            return look


# --------------------------------------------------------------------------- Windows: Raw Input + SendInput

OUR_MARK = (
    0x0B07A1  # dwExtraInfo on everything we send, so we can tell our AI from a person
)
_WHEEL = 120


def parse_raw(buf: bytes) -> List[Tuple]:
    """One Windows RAWINPUT record -> events: ("key", name, down, ours), ("move", dx, dy, ours), ("wheel", n, ours)."""
    p = struct.calcsize("P")
    head = 8 + 2 * p  # dwType, dwSize, hDevice, wParam
    if len(buf) < head + 16:
        return []
    kind = struct.unpack_from("<I", buf, 0)[0]
    if kind == 1:
        make, flags, _res, _vkey, _msg, extra = struct.unpack_from("<HHHHII", buf, head)
        ext = bool(flags & 2)
        if flags & 4 or make in (0, 0xFF) or (ext and make in (0x2A, 0x36)):
            return []  # Pause's odd sequence, overruns, and the fake Shift sent around the arrow keys
        name = _BY_SCAN.get((make, ext))
        return [("key", name, not flags & 1, extra == OUR_MARK)] if name else []
    if kind != 0 or len(buf) < head + 24:
        return []
    mode, _pad, bits, data, _raw, x, y, extra = struct.unpack_from("<HHHHIiiI", buf, head)  # fmt: skip
    ours, out = extra == OUR_MARK, []
    if (
        x or y
    ) and not mode & 1:  # bit 0: absolute (remote desktop, tablet), not a movement
        out.append(("move", x, y, ours))
    for down_bit, name in ((1, "left"), (4, "right"), (16, "middle"), (64, "Mouse4"), (256, "Mouse5")):  # fmt: skip
        if bits & down_bit:
            out.append(("key", name, True, ours))
        if bits & (down_bit << 1):
            out.append(("key", name, False, ours))
    if bits & 0x0400:
        n = struct.unpack("<h", struct.pack("<H", data))[0]
        out.append(("wheel", int(round(n / _WHEEL)) or (1 if n > 0 else -1), ours))
    return out


class _WinRaw(threading.Thread):
    """Listens with Raw Input (a hidden message window), also while the game is in front."""

    def __init__(self, watcher: InputWatcher):
        super().__init__(daemon=True, name="raw-input")
        self.watcher = watcher
        self.error: Optional[str] = None
        self._tid = 0
        self._ready = threading.Event()
        self.start()
        self._ready.wait(5)
        if self.error or not self._tid:
            raise OSError(self.error or "Raw Input did not start")

    def run(self) -> None:
        import ctypes
        from ctypes import wintypes as wt

        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class Device(ctypes.Structure):
            _fields_ = [
                ("page", wt.USHORT),
                ("usage", wt.USHORT),
                ("flags", wt.DWORD),
                ("target", wt.HWND),
            ]

        u32.CreateWindowExW.restype = wt.HWND
        u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]  # fmt: skip
        u32.GetRawInputData.argtypes = [ctypes.c_void_p, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]  # fmt: skip
        u32.GetRawInputData.restype = wt.UINT
        u32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(Device), wt.UINT, wt.UINT]  # fmt: skip
        u32.RegisterRawInputDevices.restype = wt.BOOL
        u32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
        u32.DispatchMessageW.restype = ctypes.c_ssize_t
        # HWND_MESSAGE (-3): a window only for messages, never shown
        hwnd = u32.CreateWindowExW(0, "STATIC", "bot-mmorpg-ai input", 0, 0, 0, 0, 0, wt.HWND(-3), None, None, None)  # fmt: skip
        if not hwnd:
            self.error = f"no message window (error {ctypes.get_last_error()})"
            self._ready.set()
            return
        sink = 0x00000100  # RIDEV_INPUTSINK: also while another window (the game) is in front
        devs = (Device * 2)(Device(1, 6, sink, hwnd), Device(1, 2, sink, hwnd))  # keyboard, mouse  # fmt: skip
        if not u32.RegisterRawInputDevices(devs, 2, ctypes.sizeof(Device)):
            self.error = f"Raw Input refused (error {ctypes.get_last_error()})"
            u32.DestroyWindow(hwnd)
            self._ready.set()
            return
        self._tid = k32.GetCurrentThreadId()
        self._ready.set()
        msg, head = wt.MSG(), 8 + 2 * struct.calcsize("P")
        try:
            while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x00FF:  # WM_INPUT
                    size = wt.UINT(0)
                    handle = ctypes.c_void_p(msg.lParam)
                    u32.GetRawInputData(handle, 0x10000003, None, ctypes.byref(size), head)  # fmt: skip
                    if 0 < size.value <= 4096:
                        buf = ctypes.create_string_buffer(size.value)
                        if u32.GetRawInputData(handle, 0x10000003, buf, ctypes.byref(size), head) == size.value:  # fmt: skip
                            self._emit(buf.raw)
                u32.DispatchMessageW(ctypes.byref(msg))  # lets Windows free the record
        finally:
            gone = (Device * 2)(Device(1, 6, 1, None), Device(1, 2, 1, None))  # RIDEV_REMOVE  # fmt: skip
            u32.RegisterRawInputDevices(gone, 2, ctypes.sizeof(Device))
            u32.DestroyWindow(hwnd)

    def _emit(self, raw: bytes) -> None:
        for ev in parse_raw(raw):
            if ev[0] == "key":
                self.watcher.on_key(*ev[1:])
            elif ev[0] == "move":
                self.watcher.on_move(*ev[1:])
            else:
                self.watcher.on_wheel(*ev[1:])

    def stop(self) -> None:
        import ctypes

        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT
        self.join(timeout=2)


class InputBlocked(OSError):
    """Windows refused our key press."""


ADMIN_HELP = (
    "Windows did not let the app press keys in this game. Your game runs as administrator: close this app, then start "
    "it with a right click, 'Run as administrator'."
)


class WinSender:
    """Presses by scan code and moves the mouse as movement, with ``SendInput``."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as wt

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD),
                        ("time", wt.DWORD), ("extra", ctypes.c_size_t)]  # fmt: skip

        class Key(ctypes.Structure):
            _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                        ("extra", ctypes.c_size_t)]  # fmt: skip

        class Union(ctypes.Union):
            _fields_ = [("mi", Mouse), ("ki", Key)]

        class Input(ctypes.Structure):
            _fields_ = [("type", wt.DWORD), ("u", Union)]

        self._ct, self._Input, self._Mouse, self._Key = ctypes, Input, Mouse, Key
        self._u32 = ctypes.WinDLL("user32", use_last_error=True)
        self._u32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(Input), ctypes.c_int]
        self._u32.SendInput.restype = wt.UINT

    def _send(self, item) -> None:
        if (
            self._u32.SendInput(1, self._ct.byref(item), self._ct.sizeof(self._Input))
            != 1
        ):
            raise InputBlocked(ADMIN_HELP)

    def _mouse(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
        i = self._Input(type=0)
        i.u.mi = self._Mouse(dx, dy, data & 0xFFFFFFFF, flags, 0, OUR_MARK)
        self._send(i)

    def key(self, name: str, down: bool) -> None:
        if name in SIDE_BUTTONS:
            self._mouse(0x0080 if down else 0x0100, data=1 + SIDE_BUTTONS.index(name))
            return
        scan, ext = SCAN[name]
        i = self._Input(type=1)
        i.u.ki = self._Key(0, scan, 0x0008 | (0x0001 if ext else 0) | (0 if down else 0x0002), 0, OUR_MARK)  # fmt: skip
        self._send(i)

    def button(self, name: str, down: bool) -> None:
        down_flag = {"left": 0x0002, "right": 0x0008, "middle": 0x0020}[name]
        self._mouse(down_flag if down else down_flag << 1)

    def move(self, dx: int, dy: int) -> None:
        self._mouse(0x0001, int(dx), int(dy))

    def wheel(self, steps: int) -> None:
        self._mouse(0x0800, data=int(steps) * _WHEEL)

    def cursor(self, x: int, y: int) -> None:
        """Put the cursor on a place of the screen (all monitors)."""
        m = self._u32.GetSystemMetrics
        left, top, w, h = m(76), m(77), max(2, m(78)), max(2, m(79))
        nx = int(round((x - left) * 65535 / (w - 1)))
        ny = int(round((y - top) * 65535 / (h - 1)))
        self._mouse(0x0001 | 0x8000 | 0x4000, nx, ny)  # MOVE | ABSOLUTE | VIRTUALDESK

    def close(self) -> None:
        pass


# --------------------------------------------------------------------------- Linux (X11)

_KEYSYMS = {
    "Escape": "Escape", "Backspace": "BackSpace", "Tab": "Tab", "Enter": "Return", "Ctrl": "Control_L",
    "Shift": "Shift_L", "Alt": "Alt_L", "Space": "space", "CapsLock": "Caps_Lock", "NumLock": "Num_Lock",
    "ScrollLock": "Scroll_Lock", "PrintScreen": "Print", "Home": "Home", "End": "End", "PageUp": "Page_Up",
    "PageDown": "Page_Down", "Insert": "Insert", "Delete": "Delete", "Left": "Left", "Right": "Right", "Up": "Up",
    "Down": "Down", "NumEnter": "KP_Enter", "Num/": "KP_Divide", "Num*": "KP_Multiply", "Num-": "KP_Subtract",
    "Num+": "KP_Add", **{f"F{i}": f"F{i}" for i in range(1, 13)},
}  # fmt: skip
_RIGHT = {"Shift_R": "Shift", "Control_R": "Ctrl", "Alt_R": "Alt", "ISO_Level3_Shift": "Alt"}  # fmt: skip


def x11_keycodes(display) -> Dict[str, int]:
    """name -> X keycode: by place for character keys (keycode = scan code + 8), by name for the rest."""
    from Xlib import XK

    codes = {}
    for name, (scan, ext) in SCAN.items():
        sym = _KEYSYMS.get(name)
        code = display.keysym_to_keycode(XK.string_to_keysym(sym)) if sym else 0
        if not code and not ext:
            code = scan + 8
        if code:
            codes[name] = int(code)
    return codes


class _X11Keys(threading.Thread):
    """Looks at the keyboard 100 times a second (a quick tap lasts about 60 ms) and listens for clicks and the wheel."""

    HZ = 100

    def __init__(self, watcher: InputWatcher):
        super().__init__(daemon=True, name="x11-input")
        from Xlib import XK
        from Xlib.display import Display

        self.watcher = watcher
        self._d = Display()
        codes = x11_keycodes(self._d)
        self._names = {c: n for n, c in codes.items()}
        for sym, n in _RIGHT.items():
            c = self._d.keysym_to_keycode(XK.string_to_keysym(sym))
            if c:
                self._names[int(c)] = n
        self._root = self._d.screen().root
        self._quit = threading.Event()
        self._mouse = None
        try:
            from pynput import mouse

            names = {
                mouse.Button.left: "left",
                mouse.Button.right: "right",
                mouse.Button.middle: "middle",
            }

            def click(_x, _y, b, down):
                n = names.get(b) or {8: "Mouse4", 9: "Mouse5"}.get(getattr(b, "value", 0))  # fmt: skip
                if n:
                    watcher.on_key(n, down, sent_recently(n))

            self._mouse = mouse.Listener(
                on_click=click,
                on_scroll=lambda _x, _y, _dx, dy: watcher.on_wheel(
                    int(dy), sent_recently("wheel")
                ),  # fmt: skip
            )
            self._mouse.start()
        except Exception:  # noqa: BLE001 - keys still work without the mouse listener
            self._mouse = None
        self.start()

    def run(self) -> None:
        px, py = None, None
        while not self._quit.is_set():
            try:
                bits = self._d.query_keymap()
                ptr = self._root.query_pointer()
            except Exception:  # noqa: BLE001 - the display went away
                break
            down = {
                self._names[c]
                for c in range(8, 256)
                if bits[c >> 3] & (1 << (c & 7)) and c in self._names
            }
            self.watcher.set_down(down | (self.watcher.down() & set(SIDE_BUTTONS)), sent_recently)  # fmt: skip
            if px is not None and (ptr.root_x != px or ptr.root_y != py):
                dx, dy = ptr.root_x - px, ptr.root_y - py
                self.watcher.on_move(dx, dy, sent_recently("move"))
            px, py = ptr.root_x, ptr.root_y
            self._quit.wait(1.0 / self.HZ)

    def stop(self) -> None:
        self._quit.set()
        if self._mouse is not None:
            self._mouse.stop()
            self._mouse.join(timeout=2)
        self.join(timeout=2)
        try:
            self._d.close()
        except Exception:  # noqa: BLE001
            pass


class X11Sender:
    """Presses keys by place with XTest."""

    def __init__(self) -> None:
        from Xlib import X
        from Xlib.display import Display
        from Xlib.ext import xtest

        self._X, self._xtest, self._d = X, xtest, Display()
        self._codes = x11_keycodes(self._d)
        self._lock = threading.Lock()

    def _fake(self, kind: int, detail: int, **kw) -> None:
        with self._lock:
            self._xtest.fake_input(self._d, kind, detail, **kw)
            self._d.flush()

    def key(self, name: str, down: bool) -> None:
        if name in SIDE_BUTTONS:
            _note_sent(name)
            self._fake(self._X.ButtonPress if down else self._X.ButtonRelease, 8 + SIDE_BUTTONS.index(name))  # fmt: skip
            return
        code = self._codes.get(name)
        if code:
            _note_sent(name)
            self._fake(self._X.KeyPress if down else self._X.KeyRelease, code)

    def button(self, name: str, down: bool) -> None:
        _note_sent(name)
        self._fake(self._X.ButtonPress if down else self._X.ButtonRelease, {"left": 1, "middle": 2, "right": 3}[name])  # fmt: skip

    def move(self, dx: int, dy: int) -> None:
        _note_sent("move")
        self._fake(self._X.MotionNotify, 1, x=int(dx), y=int(dy))  # 1: relative

    def wheel(self, steps: int) -> None:
        _note_sent("wheel")
        for _ in range(abs(int(steps))):
            for kind in (self._X.ButtonPress, self._X.ButtonRelease):
                self._fake(kind, 4 if steps > 0 else 5)

    def cursor(self, x: int, y: int) -> None:
        _note_sent("move")
        self._fake(self._X.MotionNotify, 0, x=int(x), y=int(y))

    def close(self) -> None:
        with self._lock:
            self._d.close()


# X11 does not say who pressed a key: remember what we sent in the last moments
_sent: Dict[str, float] = {}


def _note_sent(name: str) -> None:
    _sent[name] = time.monotonic()


def sent_recently(name: str, within: float = 0.35) -> bool:
    return time.monotonic() - _sent.get(name, -1e9) < within


# --------------------------------------------------------------------------- anything else: pynput


class _PynputKeys:
    """macOS and systems without the two above: pynput's listeners (needs the system's permission)."""

    def __init__(self, watcher: InputWatcher):
        from pynput import keyboard, mouse

        special = {
            getattr(keyboard.Key, a): n
            for a, n in {
                "space": "Space", "tab": "Tab", "shift": "Shift", "shift_r": "Shift", "ctrl": "Ctrl", "ctrl_r": "Ctrl",
                "alt": "Alt", "alt_r": "Alt", "esc": "Escape", "enter": "Enter", "backspace": "Backspace", "up": "Up",
                "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End", "page_up": "PageUp",
                "page_down": "PageDown", "delete": "Delete", **{f"f{i}": f"F{i}" for i in range(1, 13)},
            }.items()
            if hasattr(keyboard.Key, a)
        }  # fmt: skip

        def name(k):
            return special.get(k) or key_name(getattr(k, "char", None) or "")

        def on(k, down):
            n = name(k)
            if n:
                watcher.on_key(n, down, sent_recently(n))

        btn = {mouse.Button.left: "left", mouse.Button.right: "right", mouse.Button.middle: "middle"}  # fmt: skip
        last = {}

        def moved(x, y):
            if last:
                watcher.on_move(int(x - last["x"]), int(y - last["y"]), sent_recently("move"))  # fmt: skip
            last.update(x=x, y=y)

        self._k = keyboard.Listener(on_press=lambda k: on(k, True), on_release=lambda k: on(k, False))  # fmt: skip
        self._m = mouse.Listener(
            on_move=moved,
            on_click=lambda _x, _y, b, down: b in btn and watcher.on_key(btn[b], down, sent_recently(btn[b])),
            on_scroll=lambda _x, _y, _dx, dy: watcher.on_wheel(int(dy), sent_recently("wheel")),
        )  # fmt: skip
        self._k.start()
        self._m.start()

    def stop(self) -> None:
        self._k.stop()
        self._m.stop()


class PynputSender:
    def __init__(self) -> None:
        from pynput.keyboard import Controller, Key
        from pynput.mouse import Button
        from pynput.mouse import Controller as Mouse

        self._k, self._m = Controller(), Mouse()
        self._btn = {"left": Button.left, "right": Button.right, "middle": Button.middle}  # fmt: skip
        self._special = {n: getattr(Key, a) for n, a in {
            "Space": "space", "Tab": "tab", "Shift": "shift", "Ctrl": "ctrl", "Alt": "alt", "Escape": "esc",
            "Enter": "enter", "Backspace": "backspace", "Up": "up", "Down": "down", "Left": "left", "Right": "right",
            "Home": "home", "End": "end", "PageUp": "page_up", "PageDown": "page_down", "Delete": "delete",
            **{f"F{i}": f"f{i}" for i in range(1, 13)},
        }.items() if hasattr(Key, a)}  # fmt: skip

    def key(self, name: str, down: bool) -> None:
        k = self._special.get(name) or (name.lower() if len(name) == 1 else None)
        if k is not None:
            _note_sent(name)
            (self._k.press if down else self._k.release)(k)

    def button(self, name: str, down: bool) -> None:
        _note_sent(name)
        (self._m.press if down else self._m.release)(self._btn[name])

    def move(self, dx: int, dy: int) -> None:
        _note_sent("move")
        self._m.move(int(dx), int(dy))

    def wheel(self, steps: int) -> None:
        _note_sent("wheel")
        self._m.scroll(0, int(steps))

    def cursor(self, x: int, y: int) -> None:
        _note_sent("move")
        self._m.position = (int(x), int(y))

    def close(self) -> None:
        pass


# --------------------------------------------------------------------------- pick the right one


def _system_backend(watcher: InputWatcher):
    if platform.system() == "Windows":
        try:
            return _WinRaw(watcher)
        except (
            OSError
        ):  # very old or locked-down systems: the slower listener still sees the keys
            return _PynputKeys(watcher)
    if platform.system() == "Linux":
        return _X11Keys(watcher)
    return _PynputKeys(watcher)


def system_sender():
    """What presses the keys on this PC: ``key``, ``button``, ``move``, ``wheel``, ``cursor``, ``close``."""
    if platform.system() == "Windows":
        return WinSender()
    if platform.system() == "Linux":
        return X11Sender()
    return PynputSender()


def cursor_state() -> Tuple[int, int, bool]:
    """Where the cursor is, and whether it is shown (games hide it while you turn the camera)."""
    if platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes as wt

        class Info(ctypes.Structure):
            _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), ("cursor", wt.HANDLE), ("pos", wt.POINT)]  # fmt: skip

        i = Info()
        i.size = ctypes.sizeof(Info)
        if ctypes.windll.user32.GetCursorInfo(ctypes.byref(i)):
            return int(i.pos.x), int(i.pos.y), bool(i.flags & 1)
        return 0, 0, False
    from pynput.mouse import Controller

    x, y = Controller().position
    return int(x), int(y), True
