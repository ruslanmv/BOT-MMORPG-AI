"""Read a gamepad that is plugged into this PC, for example a DualSense while its owner plays with PS Remote Play.

    python devtools/windows_pc/gamepad_read.py list
    python devtools/windows_pc/gamepad_read.py watch --seconds 20      # press buttons: do the right names appear?

Reads only, with Windows' own joystick functions: it cannot press a button, and nothing is stored."""

from __future__ import annotations

import argparse
import ctypes
import sys
import time

# The order in which a DualSense or DualShock 4 reports its buttons over USB. To be confirmed with `watch`.
BUTTONS = ("square", "cross", "circle", "triangle", "l1", "r1", "l2", "r2", "create", "options", "l3", "r3", "ps", "touchpad")  # fmt: skip
SONY = 0x054C


class Now(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("size", "flags", "x", "y", "z", "r", "u", "v", "buttons", "number", "pov", "r1", "r2")]  # fmt: skip


def state(raw) -> dict:
    """Sticks from -1 to 1 (right and down are positive), triggers from 0 to 1, and the names of the held buttons."""
    stick = lambda v: round(max(-1.0, min(1.0, v / 32767.5 - 1)), 3)  # noqa: E731
    held = [n for i, n in enumerate(BUTTONS) if raw.buttons >> i & 1]
    if (
        raw.pov <= 35999
    ):  # hundredths of a degree, clockwise from up; anything else: not pressed
        a = raw.pov / 100
        held += [n for n, ok in (("up", a <= 45 or a >= 315), ("right", 45 <= a <= 135), ("down", 135 <= a <= 225), ("left", 225 <= a <= 315)) if ok]  # fmt: skip
    return {"left": (stick(raw.x), stick(raw.y)), "right": (stick(raw.z), stick(raw.r)),
            "l2": round(raw.u / 65535, 3), "r2": round(raw.v / 65535, 3), "held": held}  # fmt: skip


def read(number: int):
    raw = Now(size=ctypes.sizeof(Now), flags=0xFF)
    return state(raw) if ctypes.windll.winmm.joyGetPosEx(number, ctypes.byref(raw)) == 0 else None  # fmt: skip


def pads() -> list:
    """(number, maker) of every connected gamepad."""
    out = []
    for i in range(ctypes.windll.winmm.joyGetNumDevs()):
        if read(i) is not None:
            caps = ctypes.create_string_buffer(1024)
            ctypes.windll.winmm.joyGetDevCapsW(i, caps, 728)
            out.append((i, int.from_bytes(caps.raw[:2], "little")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("list", "watch"))
    ap.add_argument("--seconds", type=float, default=20)
    a = ap.parse_args()
    if sys.platform != "win32":
        raise SystemExit("only on Windows")
    found = pads()
    print(
        [{"number": i, "sony": m == SONY} for i, m in found] or "no gamepad on this PC"
    )
    if a.what == "list" or not found:
        return 0
    number = next((i for i, m in found if m == SONY), found[0][0])
    last, end = None, time.time() + a.seconds
    while time.time() < end:
        s = read(number)
        if s is None:
            print("the gamepad is gone")
            return 1
        rough = (s["held"], *(round(v) for v in (*s["left"], *s["right"], s["l2"], s["r2"])))  # fmt: skip
        if rough != last:
            print(f"{a.seconds - (end - time.time()):5.1f}s", s, flush=True)
            last = rough
        time.sleep(1 / 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
