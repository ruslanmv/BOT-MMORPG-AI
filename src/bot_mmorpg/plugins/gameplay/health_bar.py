"""Drink a potion when health gets low (an extra the player switches on, docs/teach-to-play.md).

The player shows the app one time where the health bar is, with full health. After that only this small part of the game
picture is read: how much of the bar is still bright and colourful. No game memory. The bar may change its colour
(green, then red) and may have numbers on it. If the bar cannot be seen (a menu, a loading screen) nothing is pressed.
"""

from __future__ import annotations

import base64
import io
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

LOW = 0.5  # drink below half
SURE_S = 0.4  # low for this long: one odd picture is not enough
WAIT_S = 10.0  # between two potions: most games have such a pause
NO_HELP = 3  # potions in a row that did not help: probably none left
SHOW_W = 960  # the picture the player draws on
FIND_S = 30.0  # time to click the game window
# the stop keys and keys that leave the game are not potion keys
KEYS = tuple("1234567890QERTFGZXCVBHJKLUIOPNMY") + ("F1", "F2", "F3", "F4", "F5")


def _bright(px) -> Tuple[Any, Any]:
    """Brightness (0-255) and colourfulness (0-1) of every pixel."""
    a = px.astype("float32")
    hi, lo = a.max(axis=-1), a.min(axis=-1)
    return hi, (hi - lo) / (hi + 1.0)


def _cut(img: Any, box) -> Any:
    import numpy as np

    a = np.asarray(img)[..., :3]
    h, w = a.shape[:2]
    x0, y0, x1, y1 = box
    left, top = int(x0 * w), int(y0 * h)
    return a[top : max(top + 1, int(round(y1 * h))), left : max(left + 1, int(round(x1 * w)))]  # fmt: skip


def _filled(px, v: float, s: float) -> float:
    hi, col = _bright(px)
    ok = hi >= 0.6 * v
    if (
        s > 0.3
    ):  # a coloured bar: bright grey or snow behind an empty bar does not count
        ok &= col >= 0.45 * s
    return float((ok.mean(axis=0) >= 0.5).mean())  # columns that are mostly bar


def _inside(img: Any, box):
    """The bar without its frame: players draw the box around the frame, and a golden frame is bright too."""
    import numpy as np

    px = _cut(img, box).astype("float32")
    h, w = px.shape[:2]
    core = px[h // 4 : max(h // 4 + 1, h - h // 4), w // 8 : w - w // 8].reshape(-1, 3)
    hi, col = _bright(core)
    if (col > 0.3).mean() < 0.4:
        return box  # a grey or white bar: its colour says nothing about the frame
    c = np.median(core[col > 0.3], axis=0)
    tone = px / (px.sum(axis=-1, keepdims=True) + 1.0)
    same = np.abs(tone - c / (c.sum() + 1.0)).sum(axis=-1) < 0.25
    rows = np.flatnonzero(same.mean(axis=1) >= 0.5)
    if not len(rows):
        return box
    cols = np.flatnonzero(same[rows[0] : rows[-1] + 1].mean(axis=0) >= 0.5)
    if len(cols) < w // 2:
        return box
    H, W = np.asarray(img).shape[:2]
    left, top = int(box[0] * W), int(box[1] * H)
    # half a pixel in, so cutting it out again gives exactly these pixels
    return [(left + cols[0] + 0.1) / W, (top + rows[0] + 0.1) / H,
            (left + cols[-1] + 1) / W, (top + rows[-1] + 1) / H]  # fmt: skip


def learn(img: Any, box) -> Dict[str, Any]:
    """Remember what a full bar looks like. ``box``: left, top, right, bottom as shares of the picture."""
    import numpy as np

    box = [min(1.0, max(0.0, float(v))) for v in box]
    if len(box) != 4 or box[2] - box[0] < 0.01 or box[3] - box[1] < 0.002:
        raise ValueError("draw a box around the whole health bar")
    if _cut(img, box).shape[1] < 20:
        raise ValueError("that box is too small: draw it around the whole health bar")
    box = [float(v) for v in _inside(img, box)]
    px = _cut(img, box)
    hi, col = _bright(px)
    colourful = col > 0.3
    if colourful.mean() > 0.4:  # leave out numbers and the frame
        v, s = float(np.median(hi[colourful])), float(np.median(col[colourful]))
    else:
        v, s = float(np.median(hi)), float(np.median(col))
    full = _filled(px, v, s)
    if v < 60 or full < 0.7:
        raise ValueError("I can't see a full bar there. Fill up your health and draw the box close around the bar")  # fmt: skip
    return {"box": box, "v": v, "s": s, "full": full}


def level(img: Any, bar: Dict[str, Any]) -> Optional[float]:
    """0 to 1, or None when there is no bar to see."""
    x = _filled(_cut(img, bar["box"]), bar["v"], bar["s"]) / bar["full"]
    return None if x < 0.03 else min(1.0, x)


class Potion:
    """``step`` answers True when the potion key should be pressed now."""

    def __init__(self, bar: Dict[str, Any]):
        self.bar, self.key = bar, bar["key"]
        self.at = float(bar.get("at", LOW))
        self.now: Optional[float] = None
        self.drunk = 0
        self.useless = 0
        self._low_since: Optional[float] = None
        self._last = float("-inf")
        self._before = 0.0

    @property
    def empty(self) -> bool:
        return self.useless >= NO_HELP

    def step(self, img: Any, t: float) -> bool:
        self.now = lv = level(img, self.bar)
        if lv is None:
            self._low_since = None
            return False
        if self.useless and lv > self._before + 0.05:
            self.useless = (
                0  # health went up: the potions work (or the player got new ones)
            )
        if lv >= self.at:
            self._low_since = None
            return False
        self._low_since = t if self._low_since is None else self._low_since
        if self.empty or t - self._low_since < SURE_S or t - self._last < WAIT_S:
            return False
        self._last, self._before = t, lv
        self.drunk += 1
        self.useless += 1
        return True


# --------------------------------------------------------------------------- where the bar is, for each game


def _file(root: Path) -> Path:
    return Path(root) / "premium" / "health_bars.json"


def _name(window: str) -> str:
    return " ".join(str(window).lower().split())[:80]


def saved(root: Path, window: str) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(_file(root).read_text(encoding="utf-8")).get(_name(window))
    except (OSError, ValueError, AttributeError):
        return None


def save(root: Path, window: str, bar: Dict[str, Any]) -> None:
    f = _file(root)
    try:
        everything = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        everything = {}
    everything[_name(window)] = bar
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(everything, indent=1), encoding="utf-8")


class ShowMe:
    """Takes one picture of the game window for the player to draw on. It stays in memory, on this PC."""

    def __init__(self, root: Path, eyes: Optional[Callable[[str], Any]] = None, sleep: Callable[[float], None] = time.sleep):  # fmt: skip
        self.root, self._sleep = Path(root), sleep
        self._eyes = eyes
        self.state: Dict[str, Any] = {"state": "idle"}
        self._img = None
        self._thread: Optional[threading.Thread] = None

    def start(self, window: str) -> Dict[str, Any]:
        window = (window or "").strip()
        if len(window) < 2:
            raise ValueError("type part of your game window's name first")
        if self._thread is not None and self._thread.is_alive():
            return self.state
        self.state = {"state": "waiting", "window": window}
        self._thread = threading.Thread(target=self._run, args=(window,), daemon=True)
        self._thread.start()
        return self.state

    def about(self, window: str) -> Dict[str, Any]:
        """What the screen shows: the picture's state, and what is saved for this game."""
        bar = saved(self.root, window)
        known = {"key": bar["key"], "at": bar["at"]} if bar else None
        return {**self.state, "saved": known, "keys": list(KEYS)}

    def _run(self, window: str) -> None:
        eyes = None
        try:
            if self._eyes is not None:
                eyes = self._eyes(window)
            else:
                from .game_window import GameEyes

                eyes = GameEyes({"title": window, "contains": "yes"})
            seen = 0
            for _ in range(int(FIND_S / 0.2)):
                view = eyes.look()
                seen = seen + 1 if view is not None else 0
                if seen >= 5:  # in front for a second: menus of Windows are gone
                    self._img = eyes.full.copy()
                    self.state = {"state": "ready", "window": window, "picture": _jpeg(self._img)}  # fmt: skip
                    return
                self._sleep(0.2)
            self.state = {"state": "error", "window": window, "why": "I didn't see your game window. Press the button, then click your game."}  # fmt: skip
        except Exception as e:  # noqa: BLE001 - shown to the player
            self.state = {"state": "error", "window": window, "why": str(e) or type(e).__name__}  # fmt: skip
        finally:
            close = getattr(eyes, "close", None)
            if callable(close):
                close()

    def keep(self, box, key: str, at: float) -> Dict[str, Any]:
        if self.state.get("state") != "ready" or self._img is None:
            raise ValueError("take a picture of your game first")
        key = str(key).upper()
        if key not in KEYS:
            raise ValueError("choose your potion key from the list")
        bar = {**learn(self._img, box), "key": key, "at": min(0.9, max(0.1, float(at)))}
        save(self.root, self.state["window"], bar)
        self.state = {"state": "saved", "window": self.state["window"], "key": key, "at": bar["at"]}  # fmt: skip
        self._img = None
        return self.state


def _jpeg(img: Any) -> str:
    import numpy as np
    from PIL import Image

    im = Image.fromarray(np.ascontiguousarray(img)[..., :3].astype(np.uint8))
    if im.width > SHOW_W:
        im = im.resize((SHOW_W, round(im.height * SHOW_W / im.width)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
