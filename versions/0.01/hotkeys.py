"""Skill and combat keys: record them, and press them again (issue #477).

A recorded action is one row of numbers, in blocks:

    keyboard (9) + gamepad (20) = 29 | mouse (0, 6 or 10) | keys (0 or 40)

The keys block is new and always last, so every older recording and model keeps its meaning. A row's width says which
blocks it has. Keep this file identical to src/bot_mmorpg/scripts/hotkeys.py (a test compares them).
"""

import platform
import time

import numpy as np

BASE = 29
MOUSE_SIZES = (0, 6, 10)

# name -> (DirectInput scan code, Windows virtual key code). The order is the order of the recorded numbers: never change it.
# Alt, Enter and Escape are left out on purpose: replayed by mistake they could close the game or type in the chat.
KEYS = {
    "1": (0x02, 0x31), "2": (0x03, 0x32), "3": (0x04, 0x33), "4": (0x05, 0x34), "5": (0x06, 0x35),
    "6": (0x07, 0x36), "7": (0x08, 0x37), "8": (0x09, 0x38), "9": (0x0A, 0x39), "0": (0x0B, 0x30),
    "-": (0x0C, 0xBD), "=": (0x0D, 0xBB),
    "F1": (0x3B, 0x70), "F2": (0x3C, 0x71), "F3": (0x3D, 0x72), "F4": (0x3E, 0x73), "F5": (0x3F, 0x74),
    "F6": (0x40, 0x75), "F7": (0x41, 0x76), "F8": (0x42, 0x77), "F9": (0x43, 0x78), "F10": (0x44, 0x79),
    "F11": (0x57, 0x7A), "F12": (0x58, 0x7B),
    "Space": (0x39, 0x20), "Shift": (0x2A, 0x10), "Ctrl": (0x1D, 0x11), "Tab": (0x0F, 0x09), "`": (0x29, 0xC0),
    "Q": (0x10, 0x51), "E": (0x12, 0x45), "R": (0x13, 0x52), "F": (0x21, 0x46), "Z": (0x2C, 0x5A),
    "X": (0x2D, 0x58), "C": (0x2E, 0x43), "V": (0x2F, 0x56), "B": (0x30, 0x42), "G": (0x22, 0x47),
    "H": (0x23, 0x48),
}  # fmt: skip
NAMES = list(KEYS)
SIZE = len(NAMES)
HOLD = {
    "Space",
    "Shift",
    "Ctrl",
}  # stay down as long as the model wants them; every other key is tapped

W, A, S, D = 0x11, 0x1E, 0x1F, 0x20
# exactly the keys of the nine movement slots: W, S, A, D, WA, WD, SA, SD, none
MOVES = [(W,), (S,), (A,), (D,), (W, A), (W, D), (S, A), (S, D), ()]


def layout(width):
    """(mouse numbers, has a keys block) for a row of this width, or None when the width is unknown."""
    for keys in (0, SIZE):
        if width - BASE - keys in MOUSE_SIZES:
            return width - BASE - keys, bool(keys)
    return None


def split(row):
    """(row without the keys block, keys block). The keys block is empty for older models."""
    row = np.asarray(row)
    known = layout(len(row))
    return (row[:-SIZE], row[-SIZE:]) if known and known[1] else (row, row[:0])


def same_width(rows, with_keys=True):
    """Rows recorded by older and newer versions, or with and without the mouse, made equally wide.

    A missing block is filled with zeros. Rows of an unknown width are returned as they came.
    """
    rows = [np.asarray(r, dtype=np.float32) for r in rows]
    known = {len(r): layout(len(r)) for r in rows}
    if not rows or None in known.values():
        return rows
    mice = {m for m, _ in known.values() if m}
    if len(mice) > 1:  # the old 6 and the new 10 mouse numbers mean different things
        return rows
    mouse = max(mice, default=0)
    keys = with_keys and any(k for _, k in known.values())
    out = []
    for r in rows:
        first, last = split(r)
        parts = [first, np.zeros(BASE + mouse - len(first), np.float32)]
        if keys:
            parts.append(last if len(last) else np.zeros(SIZE, np.float32))
        out.append(np.concatenate(parts))
    return out


def loss_weights(actions, most=10.0):
    """How much each number counts when it is on, or None without a keys block.

    A skill is pressed in few pictures. Counted like the rest, "never press it" would be a good answer for the model.
    """
    actions = np.asarray(actions)
    known = layout(actions.shape[1])
    if not known or not known[1]:
        return None
    weights = np.ones(actions.shape[1], np.float32)
    on = np.maximum((actions[:, -SIZE:] > 0.5).sum(0), 1)
    weights[-SIZE:] = np.clip(np.sqrt((len(actions) - on) / on), 1.0, most)
    return weights


class KeyReader:
    """Which of the keys were down since the last picture. Short taps between two pictures count too."""

    def __init__(self, state=None):
        self._state, self._down, self._tapped, self._listener = (
            state,
            set(),
            set(),
            None,
        )
        if state is None and platform.system() == "Windows":
            import ctypes

            read = ctypes.windll.user32.GetAsyncKeyState
            read.restype = ctypes.c_short
            self._state = lambda name: (
                read(KEYS[name][1]) != 0
            )  # down now, or tapped since the last question
        elif state is None:
            try:
                from pynput import keyboard

                self._listener = keyboard.Listener(
                    on_press=self._press, on_release=self._release
                )
                self._listener.start()
            except Exception:  # noqa: BLE001 -- no display or no pynput: the keys block stays zero
                self._listener = None
        self.read()  # forget what was pressed before the recording

    @staticmethod
    def _name(key):
        char = getattr(key, "char", None)
        name = (
            char.upper()
            if char
            else str(getattr(key, "name", "")).split("_")[0].capitalize()
        )
        return name if name in KEYS else None

    def _press(self, key):
        name = self._name(key)
        if name:
            self._down.add(name)
            self._tapped.add(name)

    def _release(self, key):
        self._down.discard(self._name(key))

    def read(self):
        if self._state is not None:
            return np.array([1.0 if self._state(n) else 0.0 for n in NAMES], np.float32)
        now, self._tapped = self._down | self._tapped, set()
        return np.array([1.0 if n in now else 0.0 for n in NAMES], np.float32)


class KeyPresser:
    """Press what the model wants. Skill keys are tapped, and tapped again while the model keeps wanting them."""

    def __init__(
        self, press, release, threshold=0.5, tap=0.06, again=0.5, clock=time.time
    ):
        self.press, self.release, self.threshold = press, release, threshold
        self.tap, self.again, self.clock = tap, again, clock
        self.down, self.last = {}, {}

    def step(self, block):
        """One picture of predictions. Returns the names of the keys pressed now."""
        now, pressed = self.clock(), []
        wanted = {n for n, p in zip(NAMES, block) if p >= self.threshold}
        for name, since in list(self.down.items()):
            if (name not in wanted) if name in HOLD else (now - since >= self.tap):
                self.release(KEYS[name][0])
                del self.down[name]
        for name in NAMES:
            if name not in wanted or name in self.down:
                continue
            if name in HOLD or now - self.last.get(name, -1e9) >= self.again:
                self.press(KEYS[name][0])
                self.down[name] = self.last[name] = now
                pressed.append(name)
        return pressed

    def move(self, slot):
        """Hold exactly the movement keys of this slot; slot 8 stands still."""
        wanted = MOVES[slot]
        for code in (W, A, S, D):
            (self.press if code in wanted else self.release)(code)

    def release_all(self):
        for name in list(self.down):
            self.release(KEYS[name][0])
        self.down.clear()
