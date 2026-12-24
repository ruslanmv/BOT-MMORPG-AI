"""▶ Play for "I'm the teacher" models: your own AI presses keys in your own game (owner, 2026-12-24).

docs/teach-to-play.md. The model looks at the screen (the same capture as when you taught it) and presses only the
keys it learned from you: W A S D and Space. It uses the app's existing key sending (``scripts/directkeys``: SendInput
on Windows, pynput elsewhere), like the original Run Bot tab.

Safety built in (none of it is a game blocklist: the app works with every game, on the player's own PC, at their
own responsibility):
* keys are pressed ONLY while the window you named is the one in front; anything else (or not knowing) pauses it and
  lets go of every key, so it never types into other apps;
* ■ Stop and a time limit (at most 30 minutes); every key is released whenever it stops, even on an error;
* the player confirms each run that they understand many online games forbid bots and can ban accounts;
* only models the player trained with "I'm the teacher" whose training check passed (``review_ready``).
No game memory is read and nothing is done to hide that a program presses the keys.
"""

from __future__ import annotations

import json
import platform
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from .teach_me import LAYOUTS, SIZE

MAX_MINUTES = 30
FPS = 10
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
SCAN = {  # DirectInput scan codes (Windows); names as config/key_maps.py writes them
    **{k: v for k, v in zip("1234567890", range(0x02, 0x0C))},
    **dict(zip("QWERTYUIOP", range(0x10, 0x1A))), **dict(zip("ASDFGHJKL", range(0x1E, 0x27))),
    **dict(zip("ZXCVBNM", range(0x2C, 0x33))),
    " ": 0x39, "SPACE": 0x39, "TAB": 0x0F, "SHIFT": 0x2A, "CTRL": 0x1D, "ALT": 0x38, "ESCAPE": 0x01,
    "-": 0x0C, "=": 0x0D, "`": 0x29, "F1": 0x3B, "F2": 0x3C, "F3": 0x3D, "F4": 0x3E, "F5": 0x3F, "F6": 0x40,
}  # fmt: skip
RESPONSIBILITY = "Many online games forbid bots and can ban your account. You use this on your own PC at your own responsibility."


class KeySender:
    """Press/release W A S D Space with the app's existing key sending; remembers what is held."""

    def __init__(
        self,
        press: Optional[Callable[[str], None]] = None,
        release: Optional[Callable[[str], None]] = None,
    ):
        if press is None or release is None:
            press, release = _system_keys()
        self._press, self._release = press, release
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
        self._release(k)

    def release_all(self) -> None:
        for k in sorted(self.held):
            try:
                self._release(k)
            except Exception:  # noqa: BLE001 - always try every key
                pass
        self.held = set()


def _system_keys():
    if platform.system() == "Windows":
        from bot_mmorpg.scripts import directkeys as dk

        return (lambda k: dk.PressKey(SCAN[k.upper()])), (
            lambda k: dk.ReleaseKey(SCAN[k.upper()])
        )
    from pynput.keyboard import Controller, Key

    kb = Controller()

    special = {" ": Key.space, "SPACE": Key.space, "TAB": Key.tab, "SHIFT": Key.shift, "CTRL": Key.ctrl,
               "ALT": Key.alt, "ESCAPE": Key.esc, **{f"F{i}": getattr(Key, f"f{i}") for i in range(1, 7)}}  # fmt: skip

    def key(k):
        return special.get(k.upper(), k.lower())

    return (lambda k: kb.press(key(k))), (lambda k: kb.release(key(k)))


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
        foreground: Callable[[], Optional[str]] = foreground_title,
        model_factory: Optional[Callable[[Path], Callable[[Any], Any]]] = None,
        mouse: Optional[MouseSender] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.data_root = Path(data_root)
        self._keys, self._source_factory, self._fg = keys, source_factory, foreground
        self._mouse = mouse
        self._model_factory = model_factory or _load_mover
        self._sleep, self._clock = sleep, clock
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.state: Dict[str, Any] = {"state": "idle"}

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
        self, job_id: str, window: str, minutes: float, accept_responsibility: bool
    ) -> Dict[str, Any]:
        if self.busy():
            raise RuntimeError("your AI is already playing: press ■ Stop first")
        if not accept_responsibility:
            raise PermissionError(RESPONSIBILITY)
        window = (window or "").strip()
        if len(window) < 2:
            raise ValueError(
                "type part of your game window's name, so keys go only to that window"
            )
        info = (
            is_mmo_model(self.data_root, job_id)
            if str(job_id).startswith("mmo:")
            else is_me_model(self.data_root, job_id)
        )
        minutes = max(0.5, min(float(minutes), MAX_MINUTES))
        self._stop.clear()
        self.state = {
            "state": "starting",
            "job_id": info["job_id"],
            "window": window,
            "minutes": minutes,
            "decisions": 0,
            "paused": 0,
        }
        self._thread = threading.Thread(
            target=self._run, args=(info, window, minutes), daemon=True
        )
        self._thread.start()
        return self.status()

    def _run(self, info, window: str, minutes: float) -> None:
        keys = self._keys or KeySender()
        player = None
        src = None
        try:
            move = self._model_factory(info["bundle"])
            if info.get("multi"):
                player = MultiPlayer(
                    keys, self._mouse or MouseSender(), getattr(move, "bindings", {})
                )
            if self._source_factory is not None:
                src = self._source_factory()
            else:
                from .teach_me import open_source

                src, _ = open_source(self.data_root)
            opener = getattr(src, "open", None)
            if callable(opener):
                opener()
            end = self._clock() + minutes * 60
            self._set(state="running")
            want = window.lower()
            while not self._stop.is_set() and self._clock() < end:
                t0 = self._clock()
                title = self._fg()
                if not title or want not in title.lower():
                    keys.release_all()  # not in front (or unknown): never type into other apps
                    if player is not None:
                        player.release_all()
                    self._set(state="paused", why="your game window is not in front")
                else:
                    fr = src.read()
                    if fr is not None:
                        m = move(getattr(fr, "image", fr))
                        if player is not None:
                            player.step(m)
                            m = "+".join(sorted(m["actions"]))[:80] or "none"
                        elif m in TAPS:
                            keys.tap(TAPS[m])
                        else:
                            keys.set(MOVE_KEYS.get(m, set()))
                        s = self.status()
                        self._set(
                            state="running",
                            why="",
                            move=m,
                            decisions=int(s.get("decisions", 0)) + 1,
                        )
                left = 1.0 / FPS - (self._clock() - t0)
                if left > 0:
                    self._sleep(left)
            self._set(
                state="stopped",
                why="time limit reached" if not self._stop.is_set() else "stopped",
            )
        except Exception as err:  # noqa: BLE001 - shown to the user
            self._set(state="error", why=f"{type(err).__name__}: {err}")
        finally:
            keys.release_all()  # always let go of every key
            if player is not None:
                player.release_all()
            closer = getattr(src, "close", None)
            if callable(closer):
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass


def _load_multi(bundle: Path, man: Dict[str, Any]):
    """MMORPG multi-head model -> picture to {"actions": set of names on, "mouse": 10 raw MouseState values}."""
    import numpy as np
    import torch
    from PIL import Image

    from bot_mmorpg.config.key_maps import KeyMap

    from ..ai_training import export as ex

    model, man = ex.load_bundle(bundle)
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

    return move
