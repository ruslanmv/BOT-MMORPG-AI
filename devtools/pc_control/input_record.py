"""Record the owner's own mouse and keys while they play a listed game window: the base program's training format.

    .venv/Scripts/python devtools/pc_control/input_record.py --exe sc2_x64.exe --seconds 300 --out E:/rec/game1.inputs.npz

Same vector as the app's recorder (src/bot_mmorpg/scripts/mouse_capture.py, `collect_data.py --mouse`):
mouse = [x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll] per frame, normalized to the GAME WINDOW's drawing area, so a
model trained on it does not depend on screen size or where the window sits. Keys are the base recorder's key list
(getkeys.keyList: letters, digits, space, a few signs) plus the MMORPG keys it lacks (0 - = ` Tab Shift Ctrl Alt
Escape Enter F1-F12 Home End NumLock PrintScreen), one column each, 1 while held.

Privacy: rows are written only while the game window is in front. When another window is in front the row is all
zeros with fg=0, so nothing typed or clicked in other programs is recorded. Only listed game windows
(record allowed in game_profiles/permissions.json, or named by the owner); "no" games are refused. This only READS input: it sends nothing to the game.

Output: <out>.npz (allow_pickle=False): t (unix seconds), mouse (N, 10) float32, keys (N, K) uint8, fg (N,) uint8,
rect (N, 4) int32 (window drawing area [left, top, width, height]); <out>.json: labels, key names, fps, game.
Pair it with game_record.py's video by time: game_record.py --inputs writes the video's start time in its json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))

import control  # noqa: E402

# the base recorder's key list (src/bot_mmorpg/scripts/getkeys.py), without importing win32api
KEY_LIST = ["\b"] + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ 123456789,.'$/\\")
# MMORPG keys the base list lacks (skills 0 - =, F-keys, modifiers, Tab targeting, camera keys), named like
# action_mapping's key_binding so config/key_maps.py can read them directly
EXTRA_KEYS = ["0", "-", "=", "`", "Tab", "Shift", "Ctrl", "Alt", "Escape", "Enter"] + [f"F{i}" for i in range(1, 13)] + [
    "Home", "End", "NumLock", "PrintScreen"]  # fmt: skip
RECORDED_KEYS = KEY_LIST + EXTRA_KEYS
MOUSE_LABELS = ["x", "y", "dx", "dy", "vx", "vy", "lmb", "rmb", "mmb", "scroll"]
_VK_FIXES = {
    "\b": 0x08,
    ",": 0xBC,
    ".": 0xBE,
    "'": 0xDE,
    "/": 0xBF,
    "\\": 0xDC,
    "$": 0x34,
}


_VK_NAMED = {"0": 0x30, "-": 0xBD, "=": 0xBB, "`": 0xC0, "Tab": 0x09, "Shift": 0x10, "Ctrl": 0x11, "Alt": 0x12,
             "Escape": 0x1B, "Enter": 0x0D, "Home": 0x24, "End": 0x23, "NumLock": 0x90, "PrintScreen": 0x2C,
             **{f"F{i}": 0x6F + i for i in range(1, 13)}}  # fmt: skip


def vk_codes() -> list:
    """Windows virtual-key codes for RECORDED_KEYS (letters, digits and space are their own ASCII codes)."""
    return [_VK_NAMED.get(k) or _VK_FIXES.get(k, ord(k)) for k in RECORDED_KEYS]


def in_front(user32, ctypes, hwnd: int, pid) -> bool:
    """The game is in front when the foreground window is its window or any other window of the same program
    (some fullscreen games put a different top-level window in front)."""
    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    if not pid or ctypes is None:
        return False
    owner = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(fg, ctypes.byref(owner))
    return owner.value == pid


def blank_row() -> tuple:
    return [0.0] * len(MOUSE_LABELS), [0] * len(RECORDED_KEYS)


def record(
    exe: str, seconds: float, out: Path, fps: int = 30, mouse_capture=None
) -> dict:
    control.check(exe, "capture")
    ctypes, _wintypes, user32 = control._win()
    w = control._find(exe)
    hwnd = w["hwnd"]
    if mouse_capture is None:
        from bot_mmorpg.scripts.mouse_capture import MouseCapture

        rect = control.client_rect(hwnd)
        mouse_capture = MouseCapture(
            (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
        )
    import numpy as np

    vks = vk_codes()
    ts, ms, ks, fgs, rects = [], [], [], [], []
    mouse_capture.start()
    t_end = time.time() + seconds
    step = 1.0 / fps
    try:
        while time.time() < t_end:
            t0 = time.time()
            rect = control.client_rect(hwnd)
            # follow the window if it moves or resizes (same normalization as MouseCapture's own region)
            mouse_capture._region = (
                rect[0],
                rect[1],
                rect[0] + rect[2],
                rect[1] + rect[3],
            )
            mouse_capture._width = max(1, rect[2])
            mouse_capture._height = max(1, rect[3])
            snap = (
                mouse_capture.snapshot()
            )  # always taken, so deltas and scroll stay per-frame
            front = in_front(user32, ctypes, hwnd, w.get("pid"))
            if front:
                mouse = [float(v) for v in snap.to_array()]
                keys = [1 if user32.GetAsyncKeyState(vk) & 0x8000 else 0 for vk in vks]
            else:
                mouse, keys = blank_row()
            ts.append(t0)
            ms.append(mouse)
            ks.append(keys)
            fgs.append(1 if front else 0)
            rects.append(rect)
            time.sleep(max(0.0, step - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        mouse_capture.stop()
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        t=np.asarray(ts, dtype=np.float64),
        mouse=np.asarray(ms, dtype=np.float32).reshape(-1, len(MOUSE_LABELS)),
        keys=np.asarray(ks, dtype=np.uint8).reshape(-1, len(RECORDED_KEYS)),
        fg=np.asarray(fgs, dtype=np.uint8),
        rect=np.asarray(rects, dtype=np.int32).reshape(-1, 4),
    )
    meta = {
        "schema": "pc-input-record.v1",
        "game": Path(exe).name,
        "fps": fps,
        "frames": len(ts),
        "frames_in_front": int(sum(fgs)),
        "t_start": ts[0] if ts else None,
        "t_end": ts[-1] if ts else None,
        "mouse_labels": MOUSE_LABELS,
        "keys": RECORDED_KEYS,
        "file": out.name,
        "note": "owner's own play; recorded only while the game window is in front; nothing sent to the game",
    }
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    control.audit(
        {
            "tool": "input_record",
            "exe": Path(exe).name,
            "frames": len(ts),
            "out": str(out),
        }
    )
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--exe", required=True, help="the game's program file, e.g. sc2_x64.exe"
    )
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--out", required=True, help="path ending in .npz")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args(argv)
    out = Path(a.out)
    if out.suffix != ".npz":
        out = out.with_suffix(".npz")
    print(json.dumps(record(a.exe, a.seconds, out, a.fps)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
