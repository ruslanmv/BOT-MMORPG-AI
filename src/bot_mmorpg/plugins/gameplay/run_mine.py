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
from typing import Any, Callable, Dict, Optional, Set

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
SCAN = {"W": 0x11, "A": 0x1E, "S": 0x1F, "D": 0x20, " ": 0x39,
        "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "TAB": 0x0F, "E": 0x12}  # DirectInput scan codes  # fmt: skip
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

        return (lambda k: dk.PressKey(SCAN[k])), (lambda k: dk.ReleaseKey(SCAN[k]))
    from pynput.keyboard import Controller, Key

    kb = Controller()

    def key(k):
        return Key.space if k == " " else Key.tab if k == "TAB" else k.lower()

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

        out = subprocess.run(
            ["xdotool", "getactivewindow", "getwindowname"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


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
        model_factory: Optional[Callable[[Path], Callable[[Any], str]]] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.data_root = Path(data_root)
        self._keys, self._source_factory, self._fg = keys, source_factory, foreground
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
        info = is_me_model(self.data_root, job_id)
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
        src = None
        try:
            move = self._model_factory(info["bundle"])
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
                    self._set(state="paused", why="your game window is not in front")
                else:
                    fr = src.read()
                    if fr is not None:
                        m = move(getattr(fr, "image", fr))
                        if m in TAPS:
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
            closer = getattr(src, "close", None)
            if callable(closer):
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass


def _load_mover(bundle: Path) -> Callable[[Any], str]:
    """Load the player's model (hash-checked, weights_only) -> picture to move name."""
    import numpy as np
    import torch
    from PIL import Image

    from ..ai_training import export as ex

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
