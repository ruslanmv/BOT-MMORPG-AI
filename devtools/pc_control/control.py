"""Let an AI coder see and drive GAME windows on the owner's Windows PC, safely (owner, 2026-12-24).

What the PC worker did by hand with computer use, as plain tools any assistant can call (MCP connector tools pc_*,
or the OllaBridge vision loop in vision_agent.py). Works with ANY game the owner names on that PC (2026-12-26):

  windows()                       game windows this PC allows (never private apps such as browsers or chat)
  screenshot(exe)                 one frame of that window's OWN pixels (Windows Graphics Capture: other windows in
                                  front never appear), PNG, cursor hidden
  move_window(exe, x, y)          e.g. keep a game off screen while another one is filmed
  click(exe, x, y, button, double)   left / right / middle click at a point of the last screenshot
  drag(exe, x1, y1, x2, y2)       press, move, release (select units, drag items)
  mouse(exe, dx, dy)              turn the camera: a relative mouse move, as in first- and third-person games
  scroll(exe, notches)            mouse wheel
  key(exe, name) / hold(exe, keys, seconds)   tap a key, or hold several keys at once (W + Shift to run)

Which games: policy.json lists some; the owner adds any game on that PC with BOTMMO_PC_GAMES=game.exe,other.exe (or *
for every window that is not private). Input works only when the owner switched it on (BOTMMO_PC_CONTROL=1), only while
that game window is in front, never with Alt or the Windows key (no Alt+F4, no Win+R).
What each game allows (record, execute, ...) is in game_profiles/permissions.json, one place for all games.
Games whose rules forbid bots (Genshin Impact, GTA V: execute "owner") work only when the owner names
that exact game on that PC (BOTMMO_PC_GAMES=GenshinImpact.exe; * never includes them), on the owner's own account and at
their own risk, single player only (owner, 2026-12-26). Competitive or anti-cheat-heavy online games ("never": Fortnite,
Apex, Guild Wars 2, ...: record and execute "no") are never touched. The app itself has no game limits; players use it at their own responsibility. Never anti-cheat, memory reading or injection. Every action goes to .dev-data/pc_control/audit.jsonl.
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


def _permissions():
    """game_profiles/permissions.json through the shared, stdlib-only reader in src/bot_mmorpg/config."""
    import importlib.util

    name = "botmmo_game_permissions"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, REPO / "src/bot_mmorpg/config/game_permissions.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses look their module up here
    spec.loader.exec_module(mod)
    return mod


def load_policy(path: Path = POLICY_FILE) -> dict:
    """Private apps (policy.json) + every game's abilities (game_profiles/permissions.json), by program file."""
    p = json.loads(path.read_text(encoding="utf-8"))
    gp = _permissions()
    rules = gp.load()
    p["_gp"], p["_rules"] = gp, rules
    p["_private"] = {e.lower() for e in p.get("private", [])}
    p["_capture"], p["_input"], p["_owner_only"], p["_never"], p["_levels"] = (
        {},
        {},
        set(),
        set(),
        {},
    )
    for gid in rules["games"]:
        perms = gp.for_game(gid, rules)
        g = rules["games"][gid]
        info = {
            "game": g.get("name", gid),
            "game_id": gid,
            "scope": g.get("scope", ""),
            "why": g.get("why", ""),
        }
        for exe in g.get("executables", []):
            e = exe.lower()
            rec, ex = perms["record"].level, perms["execute"].level
            p["_levels"][e] = (rec, ex, info)
            if rec == "yes":
                p["_capture"][e] = info
            if ex == "yes":
                p["_input"][e] = info
            if "owner" in (rec, ex):
                p["_owner_only"].add(e)
            if rec == "no" and ex == "no":
                p["_never"].add(e)
    return p


def owner_games() -> set:
    """The games the owner allowed on this PC: BOTMMO_PC_GAMES=a.exe,b.exe or * (every window that is not private)."""
    return {
        g.strip().lower()
        for g in os.environ.get("BOTMMO_PC_GAMES", "").split(",")
        if g.strip()
    }


def check(exe: str, action: str, policy: dict | None = None) -> dict:
    """Raise ControlError unless `action` ('capture' = record, 'input' = execute) is allowed on this program file."""
    if action not in ("capture", "input"):
        raise ControlError(f"unknown action {action!r}")
    policy = policy or load_policy()
    e = Path(exe).name.lower()
    if e in policy["_private"]:
        raise ControlError(
            f"{e} is a private app (policy.json 'private'): it is never seen or driven"
        )
    rec, ex, info = policy["_levels"].get(
        e, ("ask", "ask", {"game": e, "game_id": None, "scope": "", "why": ""})
    )
    level = rec if action == "capture" else ex
    ability = "record" if action == "capture" else "execute"
    mine = owner_games()
    named, star = e in mine, "*" in mine
    if level == "no":
        raise ControlError(f"{e} is on the never list for {ability} (game_profiles/permissions.json): {info.get('why') or 'its rules forbid it'}")  # fmt: skip
    if level == "owner" and not named:
        raise ControlError(
            f"{e} forbids bots in its rules: only the owner can allow it, by naming it exactly on this PC "
            f"(BOTMMO_PC_GAMES={e}; * does not include it). Their own account and risk; single player only"
        )
    if level == "ask" and not (named or star):
        if action == "capture":
            raise ControlError(f"{e} is not a listed game window; the owner adds a game on this PC with BOTMMO_PC_GAMES={e}")  # fmt: skip
        raise ControlError(
            f"{e} may not receive input; the owner allows it on this PC with BOTMMO_PC_GAMES={e}"
        )
    if action == "input" and os.environ.get("BOTMMO_PC_CONTROL") != "1":
        raise ControlError(
            "input is off: the owner switches it on with BOTMMO_PC_CONTROL=1 on this PC"
        )
    return {
        **info,
        "scope": info.get("scope")
        or ("owner's choice (BOTMMO_PC_GAMES)" if level != "yes" else ""),
    }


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
    """Visible windows of allowed games only (with whether input is allowed); everything else stays private."""
    policy = policy or load_policy()
    res = []
    for w in _all_windows():
        e = Path(w["exe"]).name
        if not w["title"] or not allowed(e, "capture", policy):
            continue
        res.append(
            {**w, "exe": e, "input_allowed": allowed(e, "input", policy, switch=False)}
        )
    return res


def allowed(
    exe: str, action: str, policy: dict | None = None, switch: bool = True
) -> bool:
    """check() as yes/no; switch=False ignores whether BOTMMO_PC_CONTROL is on (to show what the policy permits)."""
    old = os.environ.get("BOTMMO_PC_CONTROL")
    try:
        if not switch:
            os.environ["BOTMMO_PC_CONTROL"] = "1"
        check(exe, action, policy)
        return True
    except ControlError:
        return False
    finally:
        if not switch:
            if old is None:
                os.environ.pop("BOTMMO_PC_CONTROL", None)
            else:
                os.environ["BOTMMO_PC_CONTROL"] = old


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


def _front(exe: str) -> tuple:
    """Bring the game window to the front and make sure it IS in front: input never lands in another app."""
    check(exe, "input")
    w = _find(exe)
    _, _, user32 = _win()
    # already in front: no Alt tap (it shows the mouse pointer in some games) and no 0.3 s of waiting before every step (2026-12-27)
    if user32.GetForegroundWindow() != w["hwnd"]:
        _focus(w["hwnd"])
    if user32.GetForegroundWindow() != w["hwnd"]:
        raise ControlError(
            f"{w['exe']} is not in front (another window kept the focus); nothing was sent"
        )
    return w, client_rect(w["hwnd"])


def _to_screen(rect: list, x: float, y: float, image_width: int) -> tuple:
    cx, cy, cw, ch = rect
    s = cw / float(image_width)
    sx, sy = int(cx + x * s), int(cy + y * s)
    if not (cx <= sx < cx + cw and cy <= sy < cy + ch):
        raise ControlError(f"({x}, {y}) is outside the game window")
    return sx, sy


BUTTONS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}


def click(exe: str, x: float, y: float, image_width: int = 1280, why: str = "", button: str = "left",
          double: bool = False) -> dict:  # fmt: skip
    """Click at (x, y) in a screenshot's pixels (taken at image_width) inside the game window."""
    if button not in BUTTONS:
        raise ControlError(f"button must be one of {sorted(BUTTONS)}")
    w, rect = _front(exe)
    sx, sy = _to_screen(rect, x, y, image_width)
    _, _, user32 = _win()
    user32.SetCursorPos(sx, sy)
    time.sleep(0.05)
    for _ in range(2 if double else 1):
        user32.mouse_event(BUTTONS[button][0], 0, 0, 0, 0)
        time.sleep(0.03)
        user32.mouse_event(BUTTONS[button][1], 0, 0, 0, 0)
        time.sleep(0.06)
    audit({"action": "click", "exe": w["exe"], "button": button, "double": double, "image_xy": [x, y],
           "screen_xy": [sx, sy], "why": why[:200]})  # fmt: skip
    return {
        "exe": w["exe"],
        "clicked": [x, y],
        "button": button,
        "double": double,
        "screen": [sx, sy],
    }


def drag(exe: str, x1: float, y1: float, x2: float, y2: float, image_width: int = 1280, button: str = "left",
         seconds: float = 0.4, why: str = "") -> dict:  # fmt: skip
    """Press at (x1, y1), move smoothly to (x2, y2), release: select units, drag items, draw a box."""
    if button not in BUTTONS:
        raise ControlError(f"button must be one of {sorted(BUTTONS)}")
    w, rect = _front(exe)
    a, b = _to_screen(rect, x1, y1, image_width), _to_screen(rect, x2, y2, image_width)
    _, _, user32 = _win()
    user32.SetCursorPos(*a)
    time.sleep(0.05)
    user32.mouse_event(BUTTONS[button][0], 0, 0, 0, 0)
    steps = max(5, int(min(seconds, 3.0) / 0.02))
    try:
        for i in range(1, steps + 1):
            user32.SetCursorPos(
                int(a[0] + (b[0] - a[0]) * i / steps),
                int(a[1] + (b[1] - a[1]) * i / steps),
            )
            time.sleep(0.02)
        time.sleep(0.15)  # stand still before letting go: a map must not slide on
    finally:  # the button is never left pressed
        user32.mouse_event(BUTTONS[button][1], 0, 0, 0, 0)
    audit(
        {
            "action": "drag",
            "exe": w["exe"],
            "button": button,
            "from": [x1, y1],
            "to": [x2, y2],
            "why": why[:200],
        }
    )
    return {"exe": w["exe"], "dragged": [[x1, y1], [x2, y2]], "button": button}


def mouse(exe: str, dx: int, dy: int, seconds: float = 0.3, why: str = "") -> dict:
    """Turn the camera: a relative mouse move (raw counts, like a hand moving the mouse), spread over `seconds`:
    it starts and ends gently, for a clean picture. It stops when another window comes to the front."""
    dx, dy = max(-3000, min(3000, int(dx))), max(-3000, min(3000, int(dy)))
    w, _ = _front(exe)
    _, _, user32 = _win()
    # by the clock, not by counting waits: a wait of 10 ms takes up to 16 on Windows, so turns took half as long again
    seconds, start, part = max(0.01, min(seconds, 3.0)), time.perf_counter(), 0.0
    done_x = done_y = 0
    while part < 1.0:
        part = min(1.0, (time.perf_counter() - start + 0.01) / seconds)
        if user32.GetForegroundWindow() != w["hwnd"]:
            raise ControlError("another window came to the front; the turn was stopped")
        soft = part * part * (3 - 2 * part)
        tx, ty = round(dx * soft), round(dy * soft)
        user32.mouse_event(
            0x0001, tx - done_x, ty - done_y, 0, 0
        )  # MOUSEEVENTF_MOVE, relative
        done_x, done_y = tx, ty
        time.sleep(0.01)
    audit({"action": "mouse", "exe": w["exe"], "dx": dx, "dy": dy, "why": why[:200]})
    return {"exe": w["exe"], "moved": [dx, dy]}


def scroll(exe: str, notches: int, why: str = "") -> dict:
    """Mouse wheel: + away from you (zoom in / up), - towards you."""
    notches = max(-20, min(20, int(notches)))
    w, _ = _front(exe)
    _, _, user32 = _win()
    user32.mouse_event(0x0800, 0, 0, notches * 120, 0)
    audit({"action": "scroll", "exe": w["exe"], "notches": notches, "why": why[:200]})
    return {"exe": w["exe"], "scrolled": notches}


VK = {"enter": 0x0D, "escape": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08, "up": 0x26, "down": 0x28,
      "left": 0x25, "right": 0x27, "shift": 0x10, "ctrl": 0x11, "capslock": 0x14, "delete": 0x2E, "insert": 0x2D,
      "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "minus": 0xBD, "equals": 0xBB, "comma": 0xBC,
      "period": 0xBE, "slash": 0xBF, "semicolon": 0xBA, "quote": 0xDE, "backquote": 0xC0, "lbracket": 0xDB,
      "rbracket": 0xDD, "backslash": 0xDC, **{f"f{i}": 0x6F + i for i in range(1, 13)}}  # fmt: skip
REFUSED = {
    "alt",
    "lalt",
    "ralt",
    "altgr",
    "win",
    "lwin",
    "rwin",
    "windows",
    "super",
    "cmd",
    "menu",
    "apps",
}
MAX_HOLD = 10.0


def vk_of(name: str) -> int:
    """Virtual-key code of a key name; Alt and the Windows key are refused (no Alt+F4, no Win+R)."""
    n = name.strip().lower()
    if n in REFUSED:
        raise ControlError(f"key {name!r} is refused: no Alt or Windows-key shortcuts")
    vk = VK.get(n) or (
        ord(n.upper()) if len(n) == 1 and n.isascii() and n.isalnum() else None
    )
    if vk is None:
        raise ControlError(
            f"unknown key {name!r}; known: a-z, 0-9, {', '.join(sorted(VK))}"
        )
    return vk


def _send(vk: int, down: bool) -> None:
    """A key press with its hardware scan code too: many games read scan codes (DirectInput), not virtual keys."""
    _, _, user32 = _win()
    sc = user32.MapVirtualKeyW(vk, 0)
    ext = (
        0x0001
        if vk in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E)
        else 0
    )  # arrows etc.
    user32.keybd_event(vk, sc, ext | (0 if down else 0x0002), 0)


def key(exe: str, name: str, why: str = "") -> dict:
    """Tap one key in the game window."""
    vk = vk_of(name)
    w, _ = _front(exe)
    _send(vk, True)
    time.sleep(0.05)
    _send(vk, False)
    audit({"action": "key", "exe": w["exe"], "key": name.lower(), "why": why[:200]})
    return {"exe": w["exe"], "key": name.lower()}


def hold(exe: str, keys: list, seconds: float, why: str = "", let_go=None) -> dict:
    """Hold several keys together for a while (W + Shift to run, A + D to strafe), then let go of all of them. They are let
    go early when another window comes to the front, or when ``let_go()`` says so (asked about 50 times a second)."""
    names = [k.lower() for k in (keys.split("+") if isinstance(keys, str) else keys)]
    vks = [vk_of(k) for k in names]
    seconds = max(0.05, min(MAX_HOLD, float(seconds)))
    w, _ = _front(exe)
    try:
        for vk in vks:
            _send(vk, True)
        user32, t0, early = _win()[2], time.perf_counter(), ""
        while (held := time.perf_counter() - t0) < seconds:
            if user32.GetForegroundWindow() != w["hwnd"]:
                early = "another window came to the front"
            elif let_go is not None and let_go():
                early = "asked to let go"
            if early:
                break
            time.sleep(min(0.02, seconds - held))
        seconds = round(min(held, seconds), 3)
    finally:
        for vk in reversed(vks):
            _send(vk, False)
    audit(
        {
            "action": "hold",
            "early": early,
            "exe": w["exe"],
            "keys": names,
            "seconds": seconds,
            "why": why[:200],
        }
    )
    return {"exe": w["exe"], "held": names, "seconds": seconds, "early": early}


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
    c.add_argument("--button", default="left", choices=sorted(BUTTONS))
    c.add_argument("--double", action="store_true")
    k = sub.add_parser("key")
    k.add_argument("exe")
    k.add_argument("name")
    h = sub.add_parser("hold", help="hold keys together, e.g. hold game.exe w+shift 2")
    h.add_argument("exe")
    h.add_argument("keys")
    h.add_argument("seconds", type=float)
    mo = sub.add_parser("mouse", help="turn the camera: relative mouse move")
    mo.add_argument("exe")
    mo.add_argument("dx", type=int)
    mo.add_argument("dy", type=int)
    sc = sub.add_parser("scroll")
    sc.add_argument("exe")
    sc.add_argument("notches", type=int)
    d = sub.add_parser("drag")
    d.add_argument("exe")
    for n in ("x1", "y1", "x2", "y2"):
        d.add_argument(n, type=float)
    d.add_argument("--width", type=int, default=1280)
    d.add_argument("--button", default="left", choices=sorted(BUTTONS))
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
            res = click(
                a.exe, a.x, a.y, a.width, why="cli", button=a.button, double=a.double
            )
        elif a.cmd == "key":
            res = key(a.exe, a.name, why="cli")
        elif a.cmd == "hold":
            res = hold(a.exe, a.keys, a.seconds, why="cli")
        elif a.cmd == "mouse":
            res = mouse(a.exe, a.dx, a.dy, why="cli")
        elif a.cmd == "scroll":
            res = scroll(a.exe, a.notches, why="cli")
        elif a.cmd == "drag":
            res = drag(a.exe, a.x1, a.y1, a.x2, a.y2, a.width, a.button, why="cli")
        else:
            res = move_window(a.exe, a.x, a.y)
    except ControlError as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
