"""Let an AI coder see and drive GAME windows on the owner's Windows PC, safely (owner, 2026-12-24).

What the PC worker did by hand with computer use, as plain tools any assistant can call (MCP connector tools pc_*,
or the OllaBridge vision loop in vision_agent.py):

  windows()                    the game windows that policy.json lists (never other apps: privacy)
  screenshot(exe)              one frame of that window's OWN pixels (Windows Graphics Capture: other windows in front
                               never appear), PNG, cursor hidden
  move_window(exe, x, y)       e.g. keep a game off screen while another one is filmed
  click(exe, x, y) / key(...)  real mouse/keyboard input, ONLY to executables policy.json allows for input, ONLY when
                               the owner switched it on (BOTMMO_PC_CONTROL=1), never to a game on the "never" list

Rules (CLAUDE.md): input only into games and menus where bots are allowed (local bot lobbies, our own servers, games
built for bots); never into online games whose rules forbid bots (Genshin Impact, Guild Wars 2, GTA Online, ...),
never anti-cheat, memory reading or injection. Every action is appended to .dev-data/pc_control/audit.jsonl.
Stdlib only (ctypes), so the connector loads it even when the project's packages are broken.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
POLICY_FILE = HERE / "policy.json"
AUDIT = REPO / ".dev-data" / "pc_control" / "audit.jsonl"


class ControlError(Exception):
    pass


def load_policy(path: Path = POLICY_FILE) -> dict:
    p = json.loads(path.read_text(encoding="utf-8"))
    p["_capture"] = {e.lower(): v for e, v in p.get("capture", {}).items()}
    p["_input"] = {e.lower(): v for e, v in p.get("input", {}).items()}
    p["_never"] = {e.lower() for e in p.get("never", [])}
    return p


def check(exe: str, action: str, policy: dict | None = None) -> dict:
    """Raise ControlError unless policy allows `action` ('capture' or 'input') on this executable."""
    policy = policy or load_policy()
    e = Path(exe).name.lower()
    if e in policy["_never"]:
        raise ControlError(
            f"{e} is on the never list: its rules forbid bots or it has anti-cheat; no tool touches it"
        )
    if action == "capture":
        if e not in policy["_capture"] and e not in policy["_input"]:
            raise ControlError(
                f"{e} is not a listed game window (policy.json 'capture'); other apps stay private"
            )
        return policy["_capture"].get(e) or policy["_input"][e]
    if action == "input":
        if e not in policy["_input"]:
            raise ControlError(
                f"{e} is not allowed to receive input (policy.json 'input')"
            )
        if os.environ.get("BOTMMO_PC_CONTROL") != "1":
            raise ControlError(
                "input is off: the owner switches it on with BOTMMO_PC_CONTROL=1 on this PC"
            )
        return policy["_input"][e]
    raise ControlError(f"unknown action {action!r}")


def audit(entry: dict) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}
    with AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# --------------------------------------------------------------------------- Windows plumbing (ctypes)


def _win():
    if os.name != "nt":
        raise ControlError(
            "pc_control drives Windows windows; this machine is not Windows"
        )
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    try:  # physical pixels, so window rectangles and captures agree at 125 % scaling
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    return ctypes, wintypes, user32


def _exe_of(pid: int) -> str:
    ctypes, wintypes, _ = _win()
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k32.CloseHandle(h)


def _all_windows() -> list:
    ctypes, wintypes, user32 = _win()
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, title, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        out.append({"hwnd": int(hwnd), "title": title.value, "pid": pid.value, "exe": _exe_of(pid.value),
                    "rect": [r.left, r.top, r.right, r.bottom]})  # fmt: skip
        return True

    user32.EnumWindows(proto(cb), 0)
    return out


def windows(policy: dict | None = None) -> list:
    """Visible windows of LISTED games only (with whether input is allowed); everything else stays private."""
    policy = policy or load_policy()
    listed = set(policy["_capture"]) | set(policy["_input"])
    res = []
    for w in _all_windows():
        e = Path(w["exe"]).name.lower()
        if e in listed and e not in policy["_never"] and w["title"]:
            res.append(
                {
                    **w,
                    "exe": Path(w["exe"]).name,
                    "input_allowed": e in policy["_input"],
                }
            )
    return res


def _find(exe: str) -> dict:
    ws = [w for w in windows() if w["exe"].lower() == Path(exe).name.lower()]
    if not ws:
        raise ControlError(f"no visible window of {exe}")
    return max(
        ws, key=lambda w: (w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1])
    )


def client_rect(hwnd: int) -> list:
    """The window's drawing area in physical screen pixels: [left, top, width, height]."""
    ctypes, wintypes, user32 = _win()
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return [pt.x, pt.y, r.right - r.left, r.bottom - r.top]


# --------------------------------------------------------------------------- the tools


def screenshot(exe: str, out: str | None = None, width: int = 1280) -> dict:
    """One frame of the game window's own pixels (ffmpeg gfxcapture), scaled to `width`, cursor hidden."""
    check(exe, "capture")
    w = _find(exe)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ControlError(
            "ffmpeg not found (install ffmpeg with gfxcapture, e.g. the gyan.dev full build)"
        )
    path = (
        Path(out)
        if out
        else Path(tempfile.gettempdir()) / f"pc_control_{Path(exe).stem}.png"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    src = (f"gfxcapture=hwnd={w['hwnd']}:capture_cursor=0:max_framerate=10,hwdownload,format=bgra,"
           f"scale={int(width)}:-2")  # fmt: skip
    r = subprocess.run([ffmpeg, "-hide_banner", "-v", "error", "-y", "-filter_complex", src, "-frames:v", "1",
                        str(path)], capture_output=True, text=True, timeout=60)  # fmt: skip
    if r.returncode != 0 or not path.exists():
        raise ControlError(f"capture failed: {r.stderr.strip()[:300]}")
    cx, cy, cw, ch = client_rect(w["hwnd"])
    meta = {"exe": w["exe"], "title": w["title"], "png": str(path), "image_width": int(width),
            "image_height": round(int(width) * ch / max(cw, 1)), "window_client": [cx, cy, cw, ch],
            "coordinates": "click/key take x, y in THIS image's pixels (0,0 = top-left of the game's drawing area)"}  # fmt: skip
    audit({"action": "screenshot", "exe": w["exe"]})
    return meta


def move_window(exe: str, x: int, y: int) -> dict:
    check(exe, "capture")
    w = _find(exe)
    _, _, user32 = _win()
    user32.SetWindowPos(
        w["hwnd"], 1, int(x), int(y), 0, 0, 0x0001 | 0x0010
    )  # HWND_BOTTOM, NOSIZE|NOACTIVATE
    audit({"action": "move_window", "exe": w["exe"], "to": [x, y]})
    return {"exe": w["exe"], "moved_to": [x, y]}


def _focus(hwnd: int) -> None:
    _, _, user32 = _win()
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.keybd_event(
        0x12, 0, 0, 0
    )  # a tap of Alt lets SetForegroundWindow succeed from a background process
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.3)


def click(exe: str, x: float, y: float, image_width: int = 1280, why: str = "") -> dict:
    """Left click at (x, y) in a screenshot's pixels (taken at image_width) inside the game window."""
    scope = check(exe, "input")
    w = _find(exe)
    _focus(w["hwnd"])
    cx, cy, cw, ch = client_rect(w["hwnd"])
    s = cw / float(image_width)
    sx, sy = int(cx + x * s), int(cy + y * s)
    if not (cx <= sx < cx + cw and cy <= sy < cy + ch):
        raise ControlError(f"({x}, {y}) is outside the game window")
    _, _, user32 = _win()
    if user32.WindowFromPoint(__import__("ctypes").wintypes.POINT(sx, sy)) == 0:
        raise ControlError("no window at that point")
    user32.SetCursorPos(sx, sy)
    time.sleep(0.05)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
    audit({"action": "click", "exe": w["exe"], "image_xy": [x, y], "screen_xy": [sx, sy], "why": why[:200],
           "scope": scope.get("scope", "") if isinstance(scope, dict) else ""})  # fmt: skip
    return {"exe": w["exe"], "clicked": [x, y], "screen": [sx, sy]}


VK = {"enter": 0x0D, "escape": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08, "up": 0x26, "down": 0x28,
      "left": 0x25, "right": 0x27}  # fmt: skip


def key(exe: str, name: str, why: str = "") -> dict:
    """One plain key (enter, escape, tab, space, arrows, a-z, 0-9) to the game window. No shortcuts with Ctrl/Alt/Win."""
    check(exe, "input")
    n = name.lower()
    vk = VK.get(n) or (ord(n.upper()) if len(n) == 1 and n.isalnum() else None)
    if vk is None:
        raise ControlError(f"key {name!r} not allowed (plain keys only)")
    w = _find(exe)
    _focus(w["hwnd"])
    _, _, user32 = _win()
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    audit({"action": "key", "exe": w["exe"], "key": n, "why": why[:200]})
    return {"exe": w["exe"], "key": n}


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("windows")
    s = sub.add_parser("screenshot")
    s.add_argument("exe")
    s.add_argument("--out")
    s.add_argument("--width", type=int, default=1280)
    c = sub.add_parser("click")
    c.add_argument("exe")
    c.add_argument("x", type=float)
    c.add_argument("y", type=float)
    c.add_argument("--width", type=int, default=1280)
    k = sub.add_parser("key")
    k.add_argument("exe")
    k.add_argument("name")
    m = sub.add_parser("move")
    m.add_argument("exe")
    m.add_argument("x", type=int)
    m.add_argument("y", type=int)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "windows":
            res = windows()
        elif a.cmd == "screenshot":
            res = screenshot(a.exe, a.out, a.width)
        elif a.cmd == "click":
            res = click(a.exe, a.x, a.y, a.width, why="cli")
        elif a.cmd == "key":
            res = key(a.exe, a.name, why="cli")
        else:
            res = move_window(a.exe, a.x, a.y)
    except ControlError as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
