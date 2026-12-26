"""Teach it to play, "I'm the teacher" mode: the player plays ANY PC game; the app learns their moves.

docs/teach-to-play.md, docs/mmorpg-production-review.md. While you play, the app looks at **your game window only**
(10 small pictures a second) and at which keys and mouse buttons **you** use. Nothing is ever sent to the game, the
game's memory is never read, and nothing leaves the PC.

What makes a recording good enough to learn from:

* **cause and effect**: each picture is stored with what you did in the moment right *after* it. The other way round
  the AI would see the result of a key (the spell already flying) and learn nothing about when to press it;
* **every tap counts**, also when it is shorter than the time between two pictures (``inputs.InputWatcher``);
* **only the game**: when another window is in front, the recording pauses. What you type in the chat is never saved;
* **written while you play**, five seconds at a time: a crash costs seconds, and long sessions don't fill the memory.

Consoles through a capture card are refused here: HDMI carries picture and sound only, never the controller's
buttons, so the app cannot see what the player pressed (CLAUDE.md: capture cards are never controller telemetry).

The recording becomes a normal AutoTeach dataset (provenance ``human_recorded``: the player's own key presses);
training then uses the existing hash-approved plan and gate, exactly like the other paths.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .inputs import ACTIONS, KEYS, Look, key_name

# The key set: W A S D + Space (the most common PC game layout). Combos map to one move each.
ME_CLASSES = [
    "none",
    "forward",
    "back",
    "left",
    "right",
    "forward_left",
    "forward_right",
    "jump",
]
ME_KEYS = ("W", "A", "S", "D", " ")
SIZE = (160, 90)  # width, height (16:9), small enough for CPU training
COUNTS = (1920.0, 1080.0)  # mouse movement is stored as a share of this many counts
FPS = 10
BLOCK = 50  # pictures per dataset episode (consecutive)
MAX_SECONDS = 1800
MAX_PAUSE_S = 600  # the game window may be away this long before the recording ends
TAIL = 30  # the last 3 seconds stay in memory: they can still be dropped (typing, switching windows)
CONSOLE_REFUSAL = (
    "A capture card shows the picture only: the app cannot see your controller's buttons, so it cannot learn "
    "your moves. Use a PC game played with the keyboard (choose Screen in Settings)."
)


# MMORPG layout: the same moves plus skills 1-5, Tab (target_nearest) and E (interact): the names and default keys of
# the app's "extended" action space (config/action_mapping.py, config/key_maps.py). Skills/Tab/E are short taps.
MMO_EXTRA = [
    "skill_1",
    "skill_2",
    "skill_3",
    "skill_4",
    "skill_5",
    "target_nearest",
    "interact",
]
LAYOUTS = {
    "wasd": {"label": "W A S D + Space", "classes": list(ME_CLASSES)},
    "mmorpg": {
        "label": "MMORPG: W A S D + Space + 1-5 skills + Tab target + E interact",
        "classes": list(ME_CLASSES) + MMO_EXTRA,
    },
}


def classes_for(layout: str) -> List[str]:
    return list(LAYOUTS.get(layout, LAYOUTS["wasd"])["classes"])


def keys_to_move(keys: Iterable[str], layout: str = "wasd") -> str:
    """Held keys -> one move. MMORPG layout: a skill (1-5) wins, then Tab (target_nearest), then E (interact); then, as in
    the basic layout, Space (a jump), forward/back with a turn, then turns."""
    k = {str(x).upper() for x in keys}
    if layout == "mmorpg":
        for n in "12345":
            if n in k:
                return f"skill_{n}"
        if "TAB" in k:
            return "target_nearest"
        if "E" in k:
            return "interact"
    if " " in k or "SPACE" in k:
        return "jump"
    w, s, a, d = "W" in k, "S" in k, "A" in k, "D" in k
    if a and d:
        a = d = False  # both turns cancel out
    if w and s:
        w = s = False
    if w and a:
        return "forward_left"
    if w and d:
        return "forward_right"
    if w:
        return "forward"
    if s:
        return "back"
    if a:
        return "left"
    if d:
        return "right"
    return "none"


def default_key_check() -> Callable[[], List[str]]:
    """The player's own keyboard (Teach/Record's key reading), plus Tab on Windows (not in its key list)."""
    from bot_mmorpg.scripts.getkeys import key_check

    try:
        import win32api as wapi  # Windows only
    except ImportError:
        from bot_mmorpg.scripts import getkeys

        def check_linux() -> List[
            str
        ]:  # Tab from the same key listener (not in getkeys' key list)
            keys = list(key_check())
            if "TAB" in getattr(getkeys, "_pressed_keys", ()):
                keys.append("TAB")
            return keys

        return check_linux

    def check() -> List[str]:
        keys = list(key_check())
        if wapi.GetAsyncKeyState(0x09):  # VK_TAB
            keys.append("TAB")
        return keys

    return check


def safe_game_name(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return (s or "my-game")[:40]


def dataset_id_for(game: str) -> str:
    return f"me-{safe_game_name(game)}-" + datetime.now(timezone.utc).strftime(
        "%Y%m%d-%H%M%S"
    )


class ChatGuard:
    """Typing is not playing: it teaches nothing, and what you write is private. Enter or / opens the chat; Enter or
    Escape closes it, and so does playing again (a key held down) or a few quiet seconds. Fast typing without Enter
    (a name, a search box) is noticed too: many different letters, and no key held down like when you walk or fight."""

    LETTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")

    def __init__(self, fps: float = FPS):
        self.fps = fps
        self.chat = False
        self.quiet = 0
        self.down: Dict[str, int] = {}  # for how many moments each key has been down
        self.playing = -(10**9)  # when a key was last held down
        self.recent: List[Tuple[int, str]] = []
        self.i = 0

    def step(self, look: Look) -> Tuple[bool, int]:
        """(is this moment typing?, how many moments before it were typing too)"""
        self.i += 1
        typed = list(look.typed)
        self.quiet = 0 if typed else self.quiet + 1
        self.down = {k: self.down.get(k, 0) + 1 for k in look.keys if k in KEYS}
        longest = max(self.down.values(), default=0)
        if longest >= 4:
            self.playing = self.i
        for k in typed:
            if k in ("Enter", "NumEnter"):
                self.chat = not self.chat
                self.recent.clear()
                if not self.chat:
                    return True, 0  # the Enter that sends the message is still typing
            elif k == "/" and not self.chat:
                self.chat = True
            elif k == "Escape" and self.chat:
                self.chat = False
                return True, 0
            elif k in self.LETTERS:
                self.recent.append((self.i, k))
        window = int(2.5 * self.fps)
        self.recent = [(i, k) for i, k in self.recent if self.i - i <= window]
        back = 0
        letters = len({k for _, k in self.recent})
        if not self.chat and letters >= 7 and self.i - self.playing > window:
            back = self.i - self.recent[0][0]  # started without Enter: drop the beginning as well  # fmt: skip
            self.chat = True
        if self.chat and (
            longest >= int(0.7 * self.fps) or self.quiet >= int(6 * self.fps)
        ):
            self.chat = False
            self.recent.clear()
        return self.chat, back


class _Blocks:
    """Writes the recording while you play, in a second thread, one 5-second block at a time."""

    def __init__(
        self, writer_factory, classes: List[str], mmo: bool, window: Dict[str, str]
    ):
        self._factory, self.classes, self.mmo = writer_factory, classes, mmo
        self.window = window  # filled while recording: how to find this game again
        self.rows: List[Tuple[Any, ...]] = []
        self.n = self.episodes = self.segment = 0
        self.writer: Any = None
        self.error: Optional[BaseException] = None
        self._q: "queue.Queue" = queue.Queue(maxsize=16)
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def add(self, row: Tuple[Any, ...]) -> None:
        self.rows.append(row)
        if len(self.rows) >= BLOCK + TAIL:
            self._send(self.rows[:BLOCK])
            self.rows = self.rows[BLOCK:]

    def cut(self, drop_last: int = 0) -> None:
        """A break: what comes next doesn't continue what came before."""
        if drop_last:
            self.rows = self.rows[:-drop_last]
        for i in range(0, len(self.rows), BLOCK):
            part = self.rows[i : i + BLOCK]
            if len(part) >= 4:
                self._send(part)
        self.rows = []
        self.segment += 1

    def _send(self, rows) -> None:
        if self.error is not None:
            raise self.error
        self._q.put((self.episodes, self.segment, rows))
        self.episodes += 1
        self.n += len(rows)

    def finish(self) -> int:
        self.cut()
        self._q.put(None)
        self._thread.join()
        if self.error is not None:
            raise self.error
        return self.n

    def _work(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                break
            if self.error is None:
                try:
                    self._write(*item)
                except BaseException as err:  # noqa: BLE001 - raised again in the recording loop
                    self.error = err
        try:
            if self.error is None and self.writer is not None:
                self.writer.save()
        except BaseException as err:  # noqa: BLE001
            self.error = err

    def _open(self) -> None:
        self.writer = w = self._factory(self.classes)
        if self.window:
            w.manifest["window"] = dict(self.window)
        if self.mmo:
            w.manifest["mmorpg_actions"] = {
                "space": "keys", "actions": list(ACTIONS), "bindings": {a: a for a in ACTIONS}, "fps": FPS,
                "mouse_counts": list(COUNTS), "labels": "what the player did right after each picture",
            }  # fmt: skip

    def _write(self, e: int, segment: int, rows) -> None:
        import numpy as np

        if self.writer is None:
            self._open()
        w, ep = self.writer, f"ep-{e:04d}"
        if self.window and w.manifest.get("window") != self.window:
            w.manifest["window"] = dict(self.window)
        meta: Dict[str, Any] = {
            "session": getattr(w, "dataset_id", ""),
            "segment": segment,
        }
        img, lab, acts, press, mice, shown = zip(*rows)
        if self.mmo:  # first the parts, then the entry that names them: a crash never leaves a broken block
            meta.update(actions_file=f"episodes/{ep}.actions.npz", mouse_file=f"episodes/{ep}.mouse.npz")  # fmt: skip
            np.savez_compressed(w.dir / "episodes" / f"{ep}.actions.npz",
                                actions=np.asarray(acts, np.uint8), presses=np.asarray(press, np.uint8))  # fmt: skip
            np.savez_compressed(w.dir / "episodes" / f"{ep}.mouse.npz",
                                mouse=np.asarray(mice, np.float32), cursor=np.asarray(shown, np.uint8))  # fmt: skip
        w.add_episode(ep, np.stack(img), np.array(lab, np.int64), provenance="human_recorded", meta=meta)  # fmt: skip


class _Checks:
    """The simple way to read inputs (which keys are held right now, a mouse vector), as an ``InputWatcher``."""

    def __init__(self, key_check, mouse_snapshot=None):
        self._keys, self._mouse, self._before = key_check, mouse_snapshot, set()

    def take(self) -> Look:
        held = {n for n in (key_name(k) for k in self._keys()) if n}
        raw = [float(v) for v in self._mouse()] if self._mouse else [0.0] * 10
        look = Look(keys=held, typed=sorted(held - self._before))
        look.buttons = {b for b, v in zip(("left", "right", "middle"), raw[6:9]) if v > 0.5}  # fmt: skip
        look.dx, look.dy = int(round(raw[2] * COUNTS[0])), int(round(raw[3] * COUNTS[1]))  # fmt: skip
        look.wheel = int(round(raw[9] * 3))
        look.raw = raw  # type: ignore[attr-defined]
        self._before = held
        return look


def mouse_vector(
    look: Look, rect, cursor: Tuple[int, int, bool], dt: float
) -> List[float]:
    """The app's 10-value mouse block (MouseState order) for one moment, inside the game window."""
    raw = getattr(look, "raw", None)
    if raw is not None:
        return list(raw)

    def clip(v: float, lo: float = -1.0) -> float:
        return max(lo, min(1.0, v))

    x, y = look.click_at or cursor[:2]
    left, top, right, bottom = rect or (0, 0, int(COUNTS[0]), int(COUNTS[1]))
    dt = max(dt, 1e-3)
    return [
        clip((x - left) / max(1, right - left), 0.0), clip((y - top) / max(1, bottom - top), 0.0),
        clip(look.dx / COUNTS[0]), clip(look.dy / COUNTS[1]),
        clip(look.dx / dt / 4000.0), clip(look.dy / dt / 4000.0),
        float("left" in look.buttons), float("right" in look.buttons), float("middle" in look.buttons),
        clip(look.wheel / 3.0),
    ]  # fmt: skip


def record(
    *,
    writer_factory: Callable[[List[str]], Any],
    source: Any,
    key_check: Optional[Callable[[], List[str]]] = None,
    seconds: float,
    fps: float = FPS,
    stop: Callable[[], bool] = lambda: False,
    progress: Callable[[int, Dict[str, int]], None] = lambda n, c: None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    layout: str = "wasd",
    mouse_snapshot: Optional[Callable[[], Sequence[float]]] = None,
    watcher: Any = None,
    cursor: Callable[[], Tuple[int, int, bool]] = lambda: (0, 0, False),
    note: Callable[..., None] = lambda **kw: None,
) -> Tuple[int, Dict[str, int]]:
    """Record ``seconds`` of play (time away from the game doesn't count). Returns (pictures, how often each move).

    ``source``: ``game_window.GameEyes`` (its ``look()`` gives None while the game isn't in front), or anything with
    ``read()``. ``watcher``: an ``inputs.InputWatcher``, or give ``key_check``/``mouse_snapshot``. ``note(...)`` gets
    ``paused`` (why there is no picture right now, or ""), ``window``, ``keys`` (how often each key was used).

    MMORPG layout ("all my keys + mouse"): each picture also gets every key and mouse button that was on, the new
    presses, the mouse block and whether the cursor was shown, next to the episode as ``<ep>.actions.npz`` and
    ``<ep>.mouse.npz`` (``mmorpg_actions`` in the manifest, space "keys"), for ``ai_training/mmorpg_trainer.py``."""
    from bot_mmorpg.config.action_mapping import normalize_mouse_vector

    from .game_window import small_picture

    inputs = watcher if watcher is not None else _Checks(key_check, mouse_snapshot)
    see = getattr(source, "look", None)
    mmo = layout == "mmorpg"
    classes = classes_for(layout)
    counts = {c: 0 for c in classes}
    index = {a: i for i, a in enumerate(ACTIONS)}
    used: Dict[str, int] = {}
    window: Dict[str, str] = {}
    blocks = _Blocks(writer_factory, classes, mmo, window)
    guard = ChatGuard(fps)
    period = 1.0 / max(1.0, float(fps))
    pending: Optional[Tuple[Any, Any, float]] = None  # a picture waiting for what you do next  # fmt: skip
    active = away = 0.0
    seen = 0
    paused = None
    inputs.take()  # what happened before doesn't count
    last = clock()
    try:
        while active < float(seconds) and away < MAX_PAUSE_S and not stop():
            t0 = clock()
            step, last = max(0.0, t0 - last), t0
            look = inputs.take()
            if see is not None:
                view = see()
                img, win = (view.image, view.window) if view is not None else (None, None)  # fmt: skip
                trouble = source.problem()
                if trouble and not source.alive:
                    raise RuntimeError(trouble)
                if (
                    trouble
                ):  # a menu or loading screen that doesn't move teaches nothing: wait
                    img, source.why = None, "nothing moves in your game"
            else:
                fr = source.read()
                img = None if fr is None else small_picture(getattr(fr, "image", fr), SIZE)  # fmt: skip
                win = None
            if pending is not None:
                before, rect, t_before = pending
                typing, back = guard.step(look)
                if (
                    see is not None and img is None
                ):  # you just left the game: these keys belong to the switch
                    blocks.cut(drop_last=3)
                elif typing:
                    blocks.cut(drop_last=back)
                else:
                    held = [" " if k == "Space" else k for k in look.keys]
                    move = keys_to_move(held, layout)
                    acts, press, raw = [], [], [0.0] * 10
                    at = (0, 0, False)
                    if mmo:
                        on, new = look.actions(), look.presses()
                        acts, press = [0] * len(ACTIONS), [0] * len(ACTIONS)
                        for a in on:
                            acts[index[a]] = 1
                            used[a] = used.get(a, 0) + (0 if a in new else 1)
                        for a, k in new.items():
                            press[index[a]] = min(255, k)
                            used[a] = used.get(a, 0) + 1
                        at = cursor()
                        raw = mouse_vector(look, rect, at, t0 - t_before)
                    blocks.add((before, classes.index(move), acts, press, normalize_mouse_vector(raw), at[2]))  # fmt: skip
                    counts[move] += 1
                    seen += 1
                    if seen % 10 == 0:
                        progress(seen, dict(counts))
                        note(keys=dict(sorted(used.items(), key=lambda kv: -kv[1])))
                pending = None
            if img is not None:
                active, away = active + step, 0.0
                pending = (img, win.rect if win else None, t0)
                if win is not None and not window:
                    window.update(win.key())
                    note(window=dict(window))
            else:
                away += step
            why = "" if img is not None or see is None else source.why
            if not why and guard.chat:
                why = "you are typing"
            if why != paused:
                paused = why
                note(paused=why)
            left = period - (clock() - t0)
            if left > 0:
                sleep(left)
    finally:
        blocks.finish()
    if see is not None and seen >= 100 and not any(used.values()) and sum(counts.values()) == counts["none"]:  # fmt: skip
        raise RuntimeError(NO_KEYS_HELP)
    return blocks.n, counts


NO_KEYS_HELP = (
    "I saw your game, but no key and no mouse button. Play with keyboard and mouse: the app can't see a controller. "
    "If you did, your game runs as administrator: start this app with a right click, “Run as administrator”."
)


def default_mouse_snapshot() -> Tuple[
    Optional[Callable[[], List[float]]], Callable[[], None]
]:
    """The player's own mouse (the app's mouse_capture, as Teach/Record --mouse) and a stop function.
    (None, no-op) if it can't run here: the MMORPG actions are still recorded, with a zero mouse block."""
    try:
        from bot_mmorpg.scripts.mouse_capture import MouseCapture

        from ..platform_bridge.frame_source import primary_screen_region

        mc = MouseCapture(primary_screen_region())
        mc.start()
        return (lambda: [float(v) for v in mc.snapshot().to_array()]), mc.stop
    except Exception:  # noqa: BLE001
        return None, (lambda: None)


def open_source(
    data_root, source_factory: Optional[Callable[[], Any]] = None
) -> Tuple[Any, str]:
    """Your game window (whichever you click after the countdown); a capture card (console) is refused for this mode."""
    if source_factory is not None:
        return source_factory(), "test source"
    from ..platform_bridge import capture_devices as cd
    from .game_window import GameEyes

    sel = cd.load_selection(data_root)
    if sel.get("kind") == "uvc":
        raise PermissionError(CONSOLE_REFUSAL)
    return GameEyes(), "your game window"


def beep(kind: str = "start") -> None:
    """A short sound while the game is in front: you can't see the app then. Silent where it isn't available."""
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_OK if kind == "start" else winsound.MB_ICONASTERISK)  # fmt: skip
    except Exception:  # noqa: BLE001
        pass
