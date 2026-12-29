"""▶ Play for "I'm the teacher" models: your own AI presses keys in your own game (owner, 2026-12-24).

docs/teach-to-play.md, docs/mmorpg-production-review.md. The model looks at your game window (the same view as when you
taught it) and presses only keys it learned from you, with the operating system's normal input (``inputs.py``).

You stay in charge (none of it is a game blocklist: the app works with every game, on the player's own PC, at their
own responsibility):
* keys are pressed ONLY while the game window is the one in front; anything else (or not knowing) pauses it and lets
  go of every key, so it never types into other apps;
* **take over any time**: touch your keys or mouse and the AI lets go at once; it goes on two seconds after you stop;
* the stop key (F9, or the next free one) works while the game is in front; also ■ Stop and a time limit (30 minutes);
* every key is released whenever it stops, even on an error;
* an extra the player can switch on: when it is stuck it tries another way (``unstuck.py``), with learned keys only;
* another one: it drinks a potion when health gets low (``health_bar.py``), with the key the player chose;
* practice mode shows what the AI would press, without pressing anything;
* the player confirms each run that they understand many online games forbid bots and can ban accounts;
* only models the player trained with "I'm the teacher" whose training check passed.
No game memory is read and nothing is done to hide that a program presses the keys.
"""

from __future__ import annotations

import json
import platform
import statistics
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import inputs as inp
from .game_window import GameEyes, Window, small_picture
from .health_bar import Potion, ShowMe
from .health_bar import saved as saved_bar
from .teach_me import LAYOUTS, SIZE
from .unstuck import ASK, Unstuck

MAX_MINUTES = 30
FPS = 10
TAP_S = 0.06  # how long a finger stays on a key: many games miss shorter taps
TAKEOVER_S = 2.0
STOP_KEYS = ("F9", "F10", "F11", "F8", "F7", "F6")
MOVE_KEYS: Dict[str, Set[str]] = {
    "none": set(),
    "forward": {"W"},
    "back": {"S"},
    "left": {"A"},
    "right": {"D"},
    "forward_left": {"W", "A"},
    "forward_right": {"W", "D"},
    "jump": {" "},
}
# MMORPG layout: skills, target and interact are TAPPED (pressed and let go), never held
TAPS: Dict[str, str] = {
    "skill_1": "1", "skill_2": "2", "skill_3": "3", "skill_4": "4", "skill_5": "5", "target_nearest": "TAB", "interact": "E",
}  # fmt: skip
SCAN = {k.upper() for k in inp.KEYS} | {" "}  # every key that can be pressed
RESPONSIBILITY = "Many online games forbid bots and can ban your account. You use this on your own PC at your own responsibility."


class KeySender:
    """Press/release single keys; remembers what is held."""

    def __init__(
        self,
        press: Optional[Callable[[str], None]] = None,
        release: Optional[Callable[[str], None]] = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if press is None or release is None:
            press, release = _system_keys()
        self._press, self._release, self._sleep = press, release, sleep
        self.held: Set[str] = set()

    def set(self, keys: Set[str]) -> None:
        for k in sorted(self.held - keys):
            self._release(k)
        for k in sorted(keys - self.held):
            self._press(k)
        self.held = set(keys)

    def tap(self, k: str) -> None:
        """Press and let go of one key (a skill, Tab, F), after letting go of the movement keys."""
        self.set(set())
        self._press(k)
        self._sleep(TAP_S)
        self._release(k)

    def release_all(self) -> None:
        for k in sorted(self.held):
            try:
                self._release(k)
            except Exception:  # noqa: BLE001 - always try every key
                pass
        self.held = set()


def _system_keys():
    sender = inp.system_sender()

    def send(k: str, down: bool) -> None:
        name = inp.key_name(k)
        if name:
            sender.key(name, down)

    return (lambda k: send(k, True)), (lambda k: send(k, False))


def foreground_title() -> Optional[str]:
    """Title of the window in front, or None if it can't be known (then we never press keys)."""
    try:
        if platform.system() == "Windows":
            import ctypes

            u = ctypes.windll.user32
            hwnd = u.GetForegroundWindow()
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            return buf.value
        import subprocess

        # The active window (window managers that report it), else the window with keyboard focus (no window
        # manager, or one that doesn't report _NET_ACTIVE_WINDOW): found in the real Flare check, 2026-12-24.
        for cmd in (
            ["getactivewindow", "getwindowname"],
            ["getwindowfocus", "-f", "getwindowname"],
        ):
            out = subprocess.run(
                ["xdotool", *cmd], capture_output=True, text=True, timeout=2
            )
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
        return None
    except Exception:  # noqa: BLE001
        return None


class MouseSender:
    """Moves the cursor and holds mouse buttons for an MMORPG model; remembers held buttons to let go of them."""

    def __init__(
        self, move=None, press=None, release=None, scroll=None, size=(1920, 1080)
    ):
        if move is None:
            move, press, release, scroll = _system_mouse()
        self._move, self._press, self._release, self._scroll = (
            move,
            press,
            release,
            scroll,
        )
        self.size = size
        self.deadzone = 0.04  # of the screen per decision (~50 px on 1280); smaller predicted moves are noise
        self.held: Set[str] = set()

    def apply(self, raw: List[float], max_step: int = 40) -> None:
        """raw = [x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll] in MouseState units (dx/dy: fraction of the screen)."""
        # Dead zone: a model's output for "mouse still" is ~0.5 ± noise, i.e. raw ±0.02 = ±25 px per decision on a 1280-px
        # screen. Without it the cursor drifted onto the toolbar in the real Flare chain check (2026-12-24).
        mx = 0.0 if abs(raw[2]) < self.deadzone else raw[2]
        my = 0.0 if abs(raw[3]) < self.deadzone else raw[3]
        dx = max(-max_step, min(max_step, int(round(mx * self.size[0]))))
        dy = max(-max_step, min(max_step, int(round(my * self.size[1]))))
        if dx or dy:
            self._move(dx, dy)
        want = {b for b, v in zip(("left", "right", "middle"), raw[6:9]) if v > 0.5}
        for b in sorted(self.held - want):
            self._release(b)
        for b in sorted(want - self.held):
            self._press(b)
        self.held = want
        steps = int(round(raw[9] * 3)) if abs(raw[9]) >= 0.2 else 0
        if steps:
            self._scroll(steps)

    def click(self, b: str) -> None:
        self._press(b)
        self._release(b)

    def release_all(self) -> None:
        for b in sorted(self.held):
            try:
                self._release(b)
            except Exception:  # noqa: BLE001
                pass
        self.held = set()


def _system_mouse():
    from pynput.mouse import Button, Controller

    m = Controller()
    btn = {"left": Button.left, "right": Button.right, "middle": Button.middle}
    return (
        (lambda dx, dy: m.move(dx, dy)),
        (lambda b: m.press(btn[b])),
        (lambda b: m.release(btn[b])),
        (lambda n: m.scroll(0, n)),
    )


# MMORPG multi-key models: movement-like actions are held while on; everything else is tapped once when it turns on
HOLD_PREFIXES = ("move_", "jump", "sprint", "crouch", "autorun", "swim_", "block")
MOUSE_KEYS = {"LMB": "left", "RMB": "right", "MMB": "middle"}


class MultiPlayer:
    """Turns one MMORPG model output (actions on + mouse block) into key and mouse actions."""

    def __init__(self, keys: "KeySender", mouse: MouseSender, bindings: Dict[str, Any]):
        self.keys, self.mouse, self.bindings = keys, mouse, bindings
        self.on: Set[str] = set()

    def step(self, out: Dict[str, Any]) -> None:
        on = set(out["actions"])
        hold: Set[str] = set()
        for a in sorted(on):
            combo = [str(k).upper() for k in (self.bindings.get(a) or ())]
            if not combo:
                continue
            if a.startswith(HOLD_PREFIXES):
                hold |= {
                    k for k in combo if k not in MOUSE_KEYS and k in SCAN
                }  # keys we cannot press are skipped
        self.keys.set(hold)
        for a in sorted(
            on - self.on
        ):  # newly on: tap skills, interact, targeting, attacks
            if a.startswith(HOLD_PREFIXES):
                continue
            combo = [str(k).upper() for k in (self.bindings.get(a) or ())]
            if len(combo) == 1 and combo[0] in MOUSE_KEYS:
                self.mouse.click(MOUSE_KEYS[combo[0]])
            elif combo and all(k in SCAN for k in combo):
                for k in combo:
                    self.keys._press(k)
                for k in reversed(combo):
                    self.keys._release(k)
        self.on = on
        self.mouse.apply(list(out["mouse"]))

    def release_all(self) -> None:
        self.keys.release_all()
        self.mouse.release_all()
        self.on = set()


class Hands:
    """Presses what the AI decided the way a hand does: held keys stay down, a tap lasts a moment."""

    def __init__(self, sender: Any):
        self.sender = sender
        self.held: Set[str] = set()
        self.due: List[Tuple[float, str]] = []  # taps to let go, and when
        self.pressed = 0

    def _set(self, name: str, down: bool) -> None:
        if name in ("ScrollUp", "ScrollDown"):
            if down:
                self.sender.wheel(1 if name == "ScrollUp" else -1)
        elif name in inp.MOUSE_ACTIONS:
            self.sender.button(inp.MOUSE_ACTIONS[name], down)
        else:
            self.sender.key(name, down)

    def hold(self, names: Set[str]) -> None:
        for k in sorted(self.held - names):
            self._set(k, False)
        for k in sorted(names - self.held, key=lambda n: (n not in ("Ctrl", "Alt", "Shift"), n)):  # fmt: skip
            self._set(k, True)
            self.pressed += 1
        self.held = set(names)

    def tap(self, name: str, now: float) -> None:
        if name in self.held or any(n == name for _, n in self.due):
            return
        self._set(name, True)
        self.pressed += 1
        self.due.append((now + TAP_S, name))

    def tick(self, now: float) -> None:
        for t, name in [d for d in self.due if d[0] <= now]:
            self._set(name, False)
            self.due.remove((t, name))

    def next_due(self) -> float:
        return min((t for t, _ in self.due), default=float("inf"))

    def release_all(self) -> None:
        for name in sorted(self.held | {n for _, n in self.due}):
            try:
                self._set(name, False)
            except Exception:  # noqa: BLE001 - always try every key
                pass
        self.held, self.due = set(), []


class _TwoSenders:
    """``KeySender`` + ``MouseSender`` as one sender (tests, and anyone who gives their own)."""

    def __init__(self, keys: "KeySender", mouse: Optional[MouseSender]):
        self._k, self._m = keys, mouse

    def key(self, name: str, down: bool) -> None:
        (self._k._press if down else self._k._release)(name)

    def button(self, name: str, down: bool) -> None:
        if self._m is not None:
            (self._m._press if down else self._m._release)(name)

    def move(self, dx: int, dy: int) -> None:
        if self._m is not None:
            self._m._move(dx, dy)

    def wheel(self, steps: int) -> None:
        if self._m is not None:
            self._m._scroll(steps)

    def cursor(self, x: int, y: int) -> None:
        if self._m is not None:
            self._m._move(x, y)


class NoSender:
    """Practice: nothing is pressed."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


ALT_NEVER = {"Tab", "F4", "Space"}  # Alt+Tab, Alt+F4 and Alt+Space leave the game


class KeysPlayer:
    """Turns one decision of a taught AI into key presses, camera turns and clicks in the game window."""

    def __init__(
        self, sender: Any, cursor: Callable[[], Tuple[int, int, bool]] = inp.cursor_state,
    ):  # fmt: skip
        self.hands, self.sender, self._cursor = Hands(sender), sender, cursor

    def step(self, d: Dict[str, Any], win: Optional[Window], now: float) -> None:
        hold, taps = set(d["hold"]), list(d["tap"])
        if "Alt" in hold or "Alt" in taps:
            hold -= ALT_NEVER
            taps = [t for t in taps if t not in ALT_NEVER]
        buttons = {"LMB", "RMB", "MMB"}
        dx, dy = (int(round(v)) for v in d.get("move", (0, 0)))
        # a mouse button that stays down turns the camera, also in games that keep showing the cursor
        dragging = bool(buttons & hold & self.hands.held)
        shown = win is not None and not dragging and self._cursor()[2]
        if shown and (taps or buttons & hold):
            # the cursor is on the screen: skills and clicks go where the player would point
            left, top, right, bottom = win.rect
            x, y = (min(0.99, max(0.01, float(v))) for v in d.get("at", (0.5, 0.5)))
            self.sender.cursor(int(left + x * (right - left)), int(top + y * (bottom - top)))  # fmt: skip
        elif not shown and (dx or dy):
            self.sender.move(dx, dy)  # the game holds the cursor: this turns the camera
        self.hands.hold(hold)
        for t in taps:
            self.hands.tap(t, now)

    def release_all(self) -> None:
        self.hands.release_all()


def stop_key_for(keys: Any) -> str:
    used = {str(k) for k in keys}
    return next((k for k in STOP_KEYS if k not in used), "F9")


def is_mmo_model(data_root: Path, ref: str) -> Dict[str, Any]:
    """An MMORPG model the player trained in the app ("mmo:<run>"): passed its test (only those are exported)."""
    from ..ai_training.dataset import safe_id

    name = safe_id(ref.split(":", 1)[1], "run")
    bundle = Path(data_root) / "premium" / "mmorpg_runs" / name
    try:
        man = json.loads((bundle / "student_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError("no trained MMORPG model with this name") from e
    if (
        man.get("task_id") != "mmorpg_imitation"
        or (man.get("label_schema") or {}).get("type") != "multi_head"
    ):
        raise ValueError("not an MMORPG model")
    if not str(man.get("dataset_id", "")).startswith("me-"):
        raise ValueError(
            "only AIs you taught yourself (I'm the teacher) can press keys in your game"
        )
    return {
        "job_id": "mmo:" + name,
        "bundle": bundle,
        "dataset_id": man["dataset_id"],
        "multi": True,
        "window": man.get("window") or {},
    }


def is_me_model(data_root: Path, job_id: str) -> Dict[str, Any]:
    """A job the player trained with "I'm the teacher" that passed its training check; else raises ValueError."""
    from ..ai_training.dataset import safe_id

    root = Path(data_root) / "premium"
    jid = safe_id(job_id)
    try:
        job = json.loads((root / "jobs" / f"{jid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError("no trained model for this job") from e
    ds_id = str(
        (job.get("plan") or {}).get("dataset_id") or job.get("dataset_id") or ""
    )
    if not ds_id.startswith("me-"):
        raise ValueError(
            "only AIs you taught yourself (I'm the teacher) can press keys in your game"
        )
    if job.get("state") != "review_ready":
        raise ValueError("this AI did not pass its training check")
    bundle = root / "runs" / jid / "bundle"
    if not (bundle / "student_manifest.json").is_file():
        raise ValueError("no trained model for this job")
    return {"job_id": jid, "bundle": bundle, "dataset_id": ds_id}


class RunMine:
    """One run at a time in a background thread; the UI polls ``status()``."""

    def __init__(
        self,
        data_root: Path,
        keys: Optional[KeySender] = None,
        source_factory: Optional[Callable[[], Any]] = None,
        foreground: Optional[Callable[[], Optional[str]]] = None,
        model_factory: Optional[Callable[[Path], Callable[[Any], Any]]] = None,
        mouse: Optional[MouseSender] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        watcher_factory: Optional[Callable[[], Any]] = None,
        sender_factory: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.data_root = Path(data_root)
        self._keys, self._source_factory, self._fg = keys, source_factory, foreground
        self._mouse = mouse
        self._model_factory = model_factory or _load_mover
        self._sleep, self._clock = sleep, clock
        self._watcher_factory, self._sender_factory = watcher_factory, sender_factory
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.state: Dict[str, Any] = {"state": "idle"}
        self.show = ShowMe(self.data_root)  # "where is your health bar?"
        self._full: Callable[[], Any] = lambda: None
        self._tally: Dict[str, float] = {}

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state)

    def _set(self, **kw) -> None:
        with self._lock:
            self.state.update(kw)

    def stop(self) -> Dict[str, Any]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        return self.status()

    def start(
        self,
        job_id: str,
        window: str,
        minutes: float,
        accept_responsibility: bool,
        practice: bool = False,
        unstuck: bool = False,
        potion: bool = False,
    ) -> Dict[str, Any]:
        if self.busy():
            raise RuntimeError("your AI is already playing: press ■ Stop first")
        if not accept_responsibility and not practice:
            raise PermissionError(RESPONSIBILITY)
        info = (
            is_mmo_model(self.data_root, job_id)
            if str(job_id).startswith("mmo:")
            else is_me_model(self.data_root, job_id)
        )
        window = (window or "").strip() or str(
            (info.get("window") or {}).get("title", "")
        )
        if len(window) < 2:
            raise ValueError(
                "type part of your game window's name, so keys go only to that window"
            )
        minutes = max(0.5, min(float(minutes), MAX_MINUTES))
        bar = saved_bar(self.data_root, window) if potion else None
        if potion and bar is None:
            raise ValueError("first show me your health bar (🧪 Drink a potion)")
        self._stop.clear()
        self._tally = {}
        self.state = {
            "state": "starting",
            "job_id": info["job_id"],
            "window": window,
            "minutes": minutes,
            "decisions": 0,
            "paused": 0,
            "practice": bool(practice),
            "unstuck": bool(unstuck),
        }
        self._thread = threading.Thread(
            target=self._run,
            args=(info, window, minutes, bool(practice), bool(unstuck), bar),
            daemon=True,
        )
        self._thread.start()
        return self.status()

    # -- what the AI looks at: (picture or None, the window, why there is no picture)
    def _view(self, info, window: str):
        if self._source_factory is None and self._fg is None:
            saved = dict(info.get("window") or {})
            if not saved or window.lower() != str(saved.get("title", "")).lower():
                saved = {"title": window, "contains": "yes"}
            eyes = GameEyes(saved)
            self._full = lambda: eyes.full

            def look():
                v = eyes.look()
                trouble = eyes.problem()
                if (
                    trouble and not eyes.alive
                ):  # later still pictures are just a quiet game
                    raise RuntimeError(trouble)
                return (v.image, v.window, "") if v is not None else (None, None, eyes.why)  # fmt: skip

            return look, eyes.close
        front = self._fg or foreground_title
        src = self._source_factory() if self._source_factory is not None else None
        if src is None:
            from .teach_me import open_source

            src, _ = open_source(self.data_root)
        opener = getattr(src, "open", None)
        if callable(opener):
            opener()
        want, full = window.lower(), [None]
        self._full = lambda: full[0]

        def look_old():
            title = front()
            if not title or want not in title.lower():
                return None, None, "your game window is not in front"
            fr = src.read()
            full[0] = None if fr is None else getattr(fr, "image", fr)
            return full[0], None, ""

        return look_old, getattr(src, "close", lambda: None)

    def _summary(self) -> Dict[str, Any]:
        """What happened, in numbers the player can check. Only things this app really counted."""
        s, t = self.status(), self._tally
        out = {k: round(v) for k, v in t.items()}
        out["stuck"] = s.get("stuck_times") if s.get("unstuck") else None
        out["potions"] = s.get("potions")
        return out

    def _rest(self, until: float, player: Any) -> None:
        """Wait for the next decision; taps are let go in time meanwhile."""
        hands = getattr(player, "hands", None)
        while not self._stop.is_set():
            now = self._clock()
            if hands is not None:
                hands.tick(now)
            if now >= until:
                return
            due = hands.next_due() if hands is not None else float("inf")
            self._sleep(max(0.001, min(until, due) - now))

    def _run(
        self,
        info,
        window: str,
        minutes: float,
        practice: bool = False,
        unstuck: bool = False,
        bar: Optional[Dict[str, Any]] = None,
    ) -> None:
        keys, player, closer, watcher = self._keys, None, None, None
        spent: "deque[float]" = deque(maxlen=100)
        try:
            move = self._model_factory(info["bundle"])
            thinks = hasattr(move, "decide")  # an "all my keys + mouse" AI
            stop_key = stop_key_for(getattr(move, "keys", ()))
            if practice:
                quiet = NoSender()
                keys = KeySender(lambda k: None, lambda k: None, sleep=lambda s: None)
                player = KeysPlayer(quiet) if thinks else None
                if info.get("multi") and not thinks:
                    player = MultiPlayer(keys, MouseSender(quiet.move, quiet.button, quiet.button, quiet.wheel),
                                         getattr(move, "bindings", {}))  # fmt: skip
            elif thinks:
                sender = (
                    self._sender_factory() if self._sender_factory
                    else _TwoSenders(keys, self._mouse) if keys is not None
                    else inp.system_sender()
                )  # fmt: skip
                player = KeysPlayer(sender)
            else:
                keys = keys or KeySender()
                if info.get("multi"):
                    player = MultiPlayer(
                        keys,
                        self._mouse or MouseSender(),
                        getattr(move, "bindings", {}),
                    )
            if self._watcher_factory is not None:
                watcher = self._watcher_factory()
            elif self._keys is None and self._source_factory is None:
                watcher = inp.InputWatcher().start()
            helper = Unstuck(_learned_keys(move, info)) if unstuck else None
            potion = Potion(bar) if bar else None
            look, closer = self._view(info, window)
            end = self._clock() + minutes * 60
            next_t = self._clock()
            human_at = float("-inf")
            n = paused = 0
            tally = {"ai_s": 0.0, "you_s": 0.0, "away_s": 0.0, "takeovers": 0}
            counting: Optional[Tuple[str, float]] = None  # who had the game since when
            self._tally = tally
            self._set(state="running", stop_key=stop_key if watcher is not None else "")

            def let_go():
                if keys is not None:
                    keys.release_all()
                if player is not None:
                    player.release_all()
                reset = getattr(move, "reset", None)
                if callable(reset):
                    reset()
                if helper is not None:
                    helper.reset()

            while not self._stop.is_set() and self._clock() < end:
                t0 = self._clock()
                if watcher is not None:
                    seen = watcher.take()
                    if stop_key in seen.typed and stop_key in seen.human_keys:
                        self._set(why=f"you pressed {stop_key}")
                        break
                    if seen.human:
                        human_at = t0
                        if helper is not None:
                            helper.person_helped()
                img, win, why = look()
                who = "away_s" if img is None else "you_s" if t0 - human_at < TAKEOVER_S else "ai_s"  # fmt: skip
                if counting is not None:
                    tally[counting[0]] += t0 - counting[1]
                    tally["takeovers"] += who == "you_s" and counting[0] != "you_s"
                counting = (who, t0)
                if img is None:
                    let_go()  # not in front (or unknown): never type into other apps
                    paused += 1
                    self._set(state="paused", why=why or "no picture", paused=paused)
                elif t0 - human_at < TAKEOVER_S:
                    let_go()
                    self._set(state="paused", why="you are playing")
                else:
                    now_held = player.hands.held if thinks else keys.held
                    way_out = helper.step(img, now_held, t0) if helper else None
                    m = move(img)
                    note = ""
                    if way_out is not None:
                        # only walking keys for a moment: no skills, no clicks, no camera
                        if thinks:
                            player.hands.hold(way_out)
                        else:
                            keys.set(way_out)
                        m, note = " + ".join(sorted(way_out)), "stuck: trying another way"  # fmt: skip
                    elif thinks:
                        player.step(m, win, self._clock())
                        m = " + ".join([*sorted(m["hold"]), *m["tap"]])[:80] or "none"
                    elif player is not None:
                        player.step(m)
                        m = "+".join(sorted(m["actions"]))[:80] or "none"
                    elif m in TAPS:
                        keys.tap(TAPS[m])
                    else:
                        keys.set(MOVE_KEYS.get(m, set()))
                    if potion is not None and potion.step(self._full(), t0):
                        if thinks:
                            player.hands.tap(potion.key, self._clock())
                        else:
                            keys.tap(potion.key)
                        note = "health is low: drinking a potion"
                    n += 1
                    spent.append(self._clock() - t0)
                    info_now: Dict[str, Any] = {}
                    if n % 10 == 0:
                        info_now["ms"] = round(1000 * statistics.median(spent), 1)
                        if thinks:
                            info_now["pressed"] = player.hands.pressed
                    if helper is not None:
                        info_now["stuck_times"] = helper.times
                        note = note or (ASK if helper.gave_up else "")
                    if potion is not None:
                        info_now["potions"] = potion.drunk
                        info_now["health"] = None if potion.now is None else round(potion.now, 2)  # fmt: skip
                        if potion.empty:
                            note = note or "The potions don't help any more. Are there any left?"  # fmt: skip
                    self._set(
                        state="running",
                        why="",
                        move=m,
                        note=note,
                        decisions=n,
                        **info_now,
                    )
                next_t = max(next_t + 1.0 / FPS, self._clock())
                self._rest(next_t, player)
            s = self.status()
            if counting is not None:
                tally[counting[0]] += self._clock() - counting[1]
            self._set(
                summary=self._summary(),  # together with "stopped": the screen stops asking then
                state="stopped",
                why="stopped"
                if self._stop.is_set()
                else s.get("why")
                if str(s.get("why", "")).startswith("you pressed")
                else "time limit reached",
            )
        except Exception as err:  # noqa: BLE001 - shown to the user
            text = str(err) if type(err) in (RuntimeError, inp.InputBlocked) else f"{type(err).__name__}: {err}"  # fmt: skip
            self._set(summary=self._summary(), state="error", why=text)
        finally:
            for letting_go in (keys, player):  # always let go of every key
                if letting_go is not None:
                    letting_go.release_all()
            for closing in (closer, getattr(watcher, "stop", None)):
                if callable(closing):
                    try:
                        closing()
                    except Exception:  # noqa: BLE001
                        pass


def _learned_keys(move: Any, info: Dict[str, Any]) -> Set[str]:
    """Every key this AI was taught, by the names its sender uses."""
    if hasattr(move, "decide"):
        return {str(k) for k in getattr(move, "keys", ())}
    if info.get("multi"):
        return {str(k).upper() for ks in (getattr(move, "bindings", None) or {}).values() for k in ks}  # fmt: skip
    classes = getattr(move, "classes", None) or MOVE_KEYS
    return {k for c in classes for k in MOVE_KEYS.get(c, ())}


class Brain:
    """A taught "all my keys + mouse" AI: a picture in, decisions out, with the same rules its check used."""

    def __init__(self, model: Any, man: Dict[str, Any]):
        import numpy as np
        import torch

        from ..ai_training import key_policy as kp

        self._np, self._torch, self._kp, self.model = np, torch, kp, model.eval()
        play, heads = man["play"], man["heads"]
        self.h = {k: tuple(v) for k, v in heads.items() if isinstance(v, (list, tuple))}
        names = man["label_schema"]["classes"][slice(*self.h["actions"])]
        self.offsets = np.asarray(play["offsets"], np.float64)
        bind = play.get("bindings") or {}
        plain = {n: n[: -len(kp.HELD)] if n.endswith(kp.HELD) else n for n in names}
        self.press_as = {n: [k for k in (inp.key_name(x) or x for x in _combo(bind.get(k0, k0)))] for n, k0 in plain.items()}  # fmt: skip
        self.keys = sorted({k for ks in self.press_as.values() for k in ks})
        self.decider = kp.Decider(names, play["policy"])
        self.look = play["look"]
        h, w = man["preprocessing"]["input_shape"][:2]
        self.size = (int(w), int(h))

    def reset(self) -> None:
        self.decider.reset()

    def decide(self, img: Any) -> Dict[str, Any]:
        np, torch, kp = self._np, self._torch, self._kp
        x = torch.from_numpy(np.ascontiguousarray(small_picture(img, self.size)))[None]
        with torch.inference_mode():
            out = self.model(x.permute(0, 3, 1, 2).float().div_(255.0))[0].numpy()
        a, mo = out[slice(*self.h["actions"])] - self.offsets, out[slice(*self.h["mouse"])]  # fmt: skip
        hold, taps = self.decider.step(1.0 / (1.0 + np.exp(-np.clip(a, -40, 40))))

        def turn(axis: str) -> float:
            z = out[slice(*self.h[f"look_{axis}"])].astype(np.float64)
            e = np.exp(z - z.max())
            return float(kp.look_move((e / e.sum())[None], self.look[axis])[0])

        if "aim" in self.h:
            from ..ai_training.aim_net import point

            at = point(out[slice(*self.h["aim"])][None])[0]
        else:
            at = 1.0 / (1.0 + np.exp(-np.clip(mo[:2], -40, 40)))
        return {
            "hold": {k for n in hold for k in self.press_as[n]},
            "tap": [k for n in taps for k in self.press_as[n]],
            "move": (turn("x"), turn("y")),
            "at": (float(at[0]), float(at[1])),
        }

    __call__ = decide


def _combo(binding: Any) -> List[str]:
    if isinstance(binding, str):
        from bot_mmorpg.config.key_maps import _keys_of

        return list(_keys_of(binding)) if len(binding) > 1 else [binding]
    return [str(k) for k in binding]


def _load_multi(bundle: Path, man: Dict[str, Any]):
    """MMORPG multi-head model -> picture to {"actions": set of names on, "mouse": 10 raw MouseState values}."""
    import numpy as np
    import torch
    from PIL import Image

    from bot_mmorpg.config.key_maps import KeyMap

    from ..ai_training import export as ex

    model, man = ex.load_bundle(bundle)
    if (man.get("training") or {}).get("space") == "keys":
        return Brain(model, man)
    model.eval()
    a0, a1 = man["heads"]["actions"]
    m0, m1 = man["heads"]["mouse"]
    names = man["label_schema"]["classes"][a0:a1]
    h, w = man["preprocessing"]["input_shape"][:2]
    space = (man.get("training") or {}).get("space") or "extended"
    signed = (2, 3, 4, 5, 9)  # dx, dy, vx, vy, scroll were stored as (v + 1) / 2

    def move(img) -> Dict[str, Any]:
        x = np.asarray(
            Image.fromarray(np.ascontiguousarray(img).astype(np.uint8))
            .convert("RGB")
            .resize((w, h))
        )
        with torch.no_grad():
            out = torch.sigmoid(
                model(
                    torch.from_numpy(x.copy()[None])
                    .permute(0, 3, 1, 2)
                    .float()
                    .div(255)
                )[0]
            )
        acts = {n for n, p in zip(names, out[a0:a1].tolist()) if p > 0.5}
        mo = out[m0:m1].tolist()
        raw = [(v * 2 - 1) if i in signed else v for i, v in enumerate(mo)]
        return {"actions": acts, "mouse": raw}

    move.bindings = KeyMap.for_space(space).bindings
    return move


def _load_mover(bundle: Path) -> Callable[[Any], Any]:
    """Load the player's model (hash-checked, weights_only) -> picture to move name."""
    import numpy as np
    import torch
    from PIL import Image

    from ..ai_training import export as ex

    man0 = json.loads(
        (Path(bundle) / "student_manifest.json").read_text(encoding="utf-8")
    )
    if (man0.get("label_schema") or {}).get("type") == "multi_head":
        return _load_multi(bundle, man0)
    model, man = ex.load_bundle(bundle)
    model.eval()
    classes = man["label_schema"]["classes"]
    if list(classes) not in [v["classes"] for v in LAYOUTS.values()]:
        raise ValueError("this model was not taught with I'm the teacher")

    def move(img) -> str:
        x = np.asarray(
            Image.fromarray(np.ascontiguousarray(img).astype(np.uint8))
            .convert("RGB")
            .resize(SIZE)
        )
        with torch.no_grad():
            t = torch.from_numpy(x.copy()[None]).permute(0, 3, 1, 2).float().div(255)
            return classes[int(model(t)[0].argmax())]

    move.classes = list(classes)
    return move
