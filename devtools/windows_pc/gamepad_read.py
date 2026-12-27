"""Read a DualSense that is plugged into this PC with a USB cable, for example while its owner plays with PS Remote Play.

    python devtools/windows_pc/gamepad_read.py list
    python devtools/windows_pc/gamepad_read.py watch --seconds 40      # press buttons: do the right names appear?

Reads only: it is opened for reading and shared with other programs, it cannot press a button, and nothing is stored.
Windows' simple joystick functions (joyGetPosEx) only gave a frozen middle position for it (2026-12-27)."""

from __future__ import annotations

import argparse
import ctypes
import sys
import time
from ctypes import wintypes as w

PADS = ("vid_054c&pid_0ce6", "vid_054c&pid_0df2")  # DualSense, DualSense Edge
# bits of the three button bytes of report 1 over USB; the lowest four bits of the first are the cross
FIRST = {4: "square", 5: "cross", 6: "circle", 7: "triangle"}
SECOND = dict(enumerate(("l1", "r1", "l2", "r2", "create", "options", "l3", "r3")))
THIRD = {0: "ps", 1: "touchpad", 2: "mute"}
CROSS = (("up",), ("up", "right"), ("right",), ("right", "down"), ("down",), ("down", "left"), ("left",), ("left", "up"))  # fmt: skip


def state(report: bytes) -> dict | None:
    """Sticks from -1 to 1 (right and down are positive), triggers from 0 to 1, and the names of the held buttons."""
    if len(report) < 11 or report[0] != 1:
        return None
    lx, ly, rx, ry, l2, r2 = report[1:7]
    stick = lambda v: round((v - 127.5) / 127.5, 3)  # noqa: E731
    held = [n for i, n in FIRST.items() if report[8] >> i & 1]
    held += [n for i, n in SECOND.items() if report[9] >> i & 1]
    held += [n for i, n in THIRD.items() if report[10] >> i & 1]
    held += CROSS[report[8] & 15] if report[8] & 15 < 8 else ()
    return {"left": (stick(lx), stick(ly)), "right": (stick(rx), stick(ry)),
            "l2": round(l2 / 255, 3), "r2": round(r2 / 255, 3), "held": held}  # fmt: skip


class _Guid(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]  # fmt: skip


class _Interface(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("kind", _Guid), ("flags", w.DWORD), ("own", ctypes.c_void_p)]  # fmt: skip


def paths() -> list:
    """Where Windows keeps the connected DualSense controllers."""
    kind, api = _Guid(), ctypes.WinDLL("setupapi", use_last_error=True)
    ctypes.windll.hid.HidD_GetHidGuid(ctypes.byref(kind))
    api.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    api.SetupDiGetClassDevsW.argtypes = (ctypes.c_void_p, w.LPCWSTR, w.HWND, w.DWORD)
    api.SetupDiEnumDeviceInterfaces.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.c_void_p)  # fmt: skip
    api.SetupDiGetDeviceInterfaceDetailW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.c_void_p)  # fmt: skip
    api.SetupDiDestroyDeviceInfoList.argtypes = (ctypes.c_void_p,)
    everything = api.SetupDiGetClassDevsW(ctypes.byref(kind), None, None, 0x12)
    out, i, one = [], 0, _Interface(size=ctypes.sizeof(_Interface))
    while api.SetupDiEnumDeviceInterfaces(everything, None, ctypes.byref(kind), i, ctypes.byref(one)):  # fmt: skip
        room = ctypes.create_string_buffer(2048)
        ctypes.cast(room, ctypes.POINTER(w.DWORD))[0] = 8  # its size on 64-bit Windows
        if api.SetupDiGetDeviceInterfaceDetailW(everything, ctypes.byref(one), room, 2048, None, None):  # fmt: skip
            path = ctypes.wstring_at(ctypes.addressof(room) + 4)
            if any(p in path.lower() for p in PADS):
                out.append(path)
        i += 1
    api.SetupDiDestroyDeviceInfoList(everything)
    return out


class Pad:
    def __init__(self, path: str):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateFileW.restype = ctypes.c_void_p
        self.api.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE)  # fmt: skip
        self.api.ReadFile.argtypes = (ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.c_void_p)  # fmt: skip
        self.api.CloseHandle.argtypes = (ctypes.c_void_p,)
        # read only; reading and writing by others stays allowed
        self.handle = self.api.CreateFileW(path, 0x80000000, 3, None, 3, 0, None)
        if self.handle in (None, ctypes.c_void_p(-1).value):
            raise OSError(f"the gamepad cannot be opened, Windows error {ctypes.get_last_error()}")  # fmt: skip
        self.room = ctypes.create_string_buffer(128)

    def read(self) -> dict | None:
        """The next report; a DualSense sends 250 a second, also when nothing is pressed. None: it is gone."""
        while True:
            n = w.DWORD()
            if not self.api.ReadFile(self.handle, self.room, 128, ctypes.byref(n), None):  # fmt: skip
                return None
            if s := state(self.room.raw[: n.value]):
                return s

    def close(self) -> None:
        self.api.CloseHandle(self.handle)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("list", "watch"))
    ap.add_argument("--seconds", type=float, default=40)
    a = ap.parse_args()
    if sys.platform != "win32":
        raise SystemExit("only on Windows")
    found = paths()
    print(f"DualSense controllers with a cable: {len(found)}", flush=True)
    if not found:
        return 1
    pad, start, last, n, seen = Pad(found[0]), time.time(), None, 0, set()
    while (t := time.time() - start) < a.seconds:
        if (s := pad.read()) is None:
            print("the gamepad is gone")
            return 1
        n += 1
        seen |= set(s["held"])
        for name in ("left", "right"):
            x, y = s[name]
            seen |= {f"{name} stick {way}" for way, ok in (("left", x < -0.8), ("right", x > 0.8), ("up", y < -0.8), ("down", y > 0.8)) if ok}  # fmt: skip
        rough = (s["held"], *(round(v) for v in (*s["left"], *s["right"], s["l2"], s["r2"])))  # fmt: skip
        if a.what == "watch" and rough != last:
            print(f"{t:5.1f}s", s, flush=True)
            last = rough
        if a.what == "list" and t > 1:
            break
    pad.close()
    print({"reports_a_second": round(n / (time.time() - start)), "now": s, "seen": sorted(seen)})  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
