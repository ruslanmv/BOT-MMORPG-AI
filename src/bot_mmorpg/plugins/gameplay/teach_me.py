"""Teach it to play, "I'm the teacher" mode: the player plays ANY PC game; the app learns their moves.

docs/teach-to-play.md. The app records the screen (the capture chosen in Settings: screen or window) and which of a
small set of keys the player is holding on **their own keyboard** (the same key reading as Teach/Record), at a few
pictures per second. Nothing is ever sent to the game, the game's memory is never read, and nothing leaves the PC.

Consoles through a capture card are refused here: HDMI carries picture and sound only, never the controller's
buttons, so the app cannot see what the player pressed (CLAUDE.md: capture cards are never controller telemetry).

The recording becomes a normal AutoTeach dataset (provenance ``human_recorded``: the player's own key presses);
training then uses the existing hash-approved plan and gate, exactly like the other paths.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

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
FPS = 10
BLOCK = 50  # pictures per dataset episode (consecutive)
MAX_SECONDS = 1800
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
    if " " in k:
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


def record(
    *,
    writer_factory: Callable[[List[str]], Any],
    source: Any,
    key_check: Callable[[], List[str]],
    seconds: float,
    fps: float = FPS,
    stop: Callable[[], bool] = lambda: False,
    progress: Callable[[int, Dict[str, int]], None] = lambda n, c: None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    layout: str = "wasd",
    mouse_snapshot: Optional[Callable[[], Sequence[float]]] = None,
) -> Tuple[int, Dict[str, int]]:
    """Record pictures + the player's moves for ``seconds``; write them as dataset episodes. Returns (frames, counts).

    MMORPG layout: each picture also gets the app's multi-key MMORPG actions (``config/key_maps.py``, "extended"
    space: several actions at once) and the 10-value mouse block (``normalize_mouse_vector``), saved next to the
    episode as ``<ep>.actions.npz`` / ``<ep>.mouse.npz`` with ``mmorpg_actions`` in the manifest: the format of
    ``devtools/pc_control/recording_to_dataset.py``, so ``ai_training/mmorpg_trainer.py`` can learn from it."""
    import numpy as np
    from PIL import Image

    frames: List[Any] = []
    labels: List[int] = []
    mmo = layout == "mmorpg"
    acts: List[Any] = []
    mice: List[Any] = []
    if mmo:
        from bot_mmorpg.config.action_mapping import normalize_mouse_vector
        from bot_mmorpg.config.key_maps import KeyMap

        keymap = KeyMap.for_space("extended")
    classes = classes_for(layout)
    counts = {c: 0 for c in classes}
    period = 1.0 / max(1.0, float(fps))
    t_end = clock() + float(seconds)
    while clock() < t_end and not stop():
        t0 = clock()
        fr = source.read()
        if fr is not None:
            img = getattr(fr, "image", fr)
            img = np.asarray(
                Image.fromarray(np.ascontiguousarray(img).astype(np.uint8))
                .convert("RGB")
                .resize(SIZE)
            )
            held = key_check()
            move = keys_to_move(held, layout)
            if mmo:
                raw = list(mouse_snapshot()) if mouse_snapshot else [0.0] * 10
                names = {
                    "Space"
                    if k == " "
                    else "Tab"
                    if str(k).upper() == "TAB"
                    else str(k).upper()
                    for k in held
                }
                acts.append(keymap.encode(names, raw))
                mice.append(normalize_mouse_vector(raw))
            frames.append(img)
            labels.append(classes.index(move))
            counts[move] += 1
            if len(frames) % 10 == 0:
                progress(len(frames), dict(counts))
        left = period - (clock() - t0)
        if left > 0:
            sleep(left)
    w = writer_factory(classes)
    n, e = 0, 0
    for start in range(0, len(frames), BLOCK):
        f, lab = frames[start : start + BLOCK], labels[start : start + BLOCK]
        if len(f) < 4:
            continue
        ep = f"ep-{e:04d}"
        meta = (
            {
                "actions_file": f"episodes/{ep}.actions.npz",
                "mouse_file": f"episodes/{ep}.mouse.npz",
            }
            if mmo
            else None
        )
        w.add_episode(
            ep,
            np.stack(f),
            np.array(lab, np.int64),
            provenance="human_recorded",
            meta=meta,
        )
        if mmo:
            sl = slice(start, start + len(f))
            np.savez_compressed(
                w.dir / "episodes" / f"{ep}.actions.npz",
                actions=np.asarray(acts[sl], np.uint8),
            )
            np.savez_compressed(
                w.dir / "episodes" / f"{ep}.mouse.npz",
                mouse=np.asarray(mice[sl], np.float32),
            )
        n, e = n + len(f), e + 1
    if mmo:
        w.manifest["mmorpg_actions"] = {
            "space": keymap.space, "actions": keymap.actions,
            "bindings": {a: "+".join(k) for a, k in keymap.bindings.items()},
            "camera_button": keymap.camera_button, "ambiguous": [list(a) for a in keymap.ambiguous],
        }  # fmt: skip
    w.save()
    return n, counts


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
    """The capture chosen in Settings; a capture card (console) is refused for this mode."""
    if source_factory is not None:
        return source_factory(), "test source"
    from ..platform_bridge import capture_devices as cd
    from ..platform_bridge.frame_source import (
        WindowCaptureSource,
        primary_screen_region,
    )

    sel = cd.load_selection(data_root)
    if sel.get("kind") == "uvc":
        raise PermissionError(CONSOLE_REFUSAL)
    return WindowCaptureSource(primary_screen_region()), "screen"
