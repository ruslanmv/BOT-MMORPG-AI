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
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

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
        return key_check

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
) -> Tuple[int, Dict[str, int]]:
    """Record pictures + the player's moves for ``seconds``; write them as dataset episodes. Returns (frames, counts)."""
    import numpy as np
    from PIL import Image

    frames: List[Any] = []
    labels: List[int] = []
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
            move = keys_to_move(key_check(), layout)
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
        w.add_episode(
            f"ep-{e:04d}",
            np.stack(f),
            np.array(lab, np.int64),
            provenance="human_recorded",
        )
        n, e = n + len(f), e + 1
    w.save()
    return n, counts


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
