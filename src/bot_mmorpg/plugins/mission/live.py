"""📜 Read the missions, live in the app: the goal, the mission's name and what people say (docs/read-missions.md).

It only watches. The picture comes from the saved capture card (console) or from the player's game window (PC). It goes to
a picture-reading model on this PC (OllaBridge Local, loopback only) and is then thrown away.

OllaBridge Local can also be linked to OllaBridge Cloud or to other online AIs, and lists their models next to the local
ones. Before the first picture the watch asks the gateway where the chosen model runs. If that is not this PC, it stops
and asks the player; only their yes, for this one session, lets pictures go out.
"""

from __future__ import annotations

import os
import statistics
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from .reader import MissionLog, Reading, reader

EVERY_S = 2.0  # at most one picture in this time
MAX_MINUTES = 120
CARD = "No picture from the capture card. Is the console on? A black picture is often HDCP: see Settings → Capture card."
NO_MODEL = "Choose a local AI model that can read pictures in Settings → AI Teacher."


def changed(a: Any, b: Any, least: float = 4.0) -> bool:
    """Is the picture different enough to be worth reading again? (mean difference of small grey pictures)"""
    import numpy as np

    small = lambda x: np.asarray(x)[::12, ::12].mean(axis=2)  # noqa: E731
    return a is None or a.shape != b.shape or float(np.abs(small(a) - small(b)).mean()) >= least  # fmt: skip


def shrink(image: Any, width: int = 1280) -> Any:
    import numpy as np
    from PIL import Image

    image = np.ascontiguousarray(image)
    im = Image.fromarray(image)
    return image if im.width <= width else np.asarray(im.resize((width, round(im.height * width / im.width)), Image.LANCZOS))  # fmt: skip


def _card(
    sel: Dict[str, Any],
) -> Tuple[Callable[[], Tuple[Any, str]], Callable[[], None]]:
    from ..platform_bridge.capture_devices import find_card
    from ..platform_bridge.frame_source import UVCCaptureSource

    src = UVCCaptureSource(find_card(sel)["index"], owner="mission reader")
    src.open()

    def look():
        f = src.read()
        if f is None:
            return None, CARD
        img = f.image
        return (None, CARD) if float(img[::16, ::16].mean()) < 3.0 else (img, "")

    return look, src.close


def _window(title: str) -> Tuple[Callable[[], Tuple[Any, str]], Callable[[], None]]:
    from ..gameplay.game_window import GameEyes

    eyes = GameEyes({"title": title, "contains": "yes"})

    def look():
        time.sleep(0.1)
        return (None, eyes.why) if eyes.look() is None else (eyes.full.copy(), "")

    return look, eyes.close


class OnlineModel(PermissionError):
    """The chosen model does not run on this PC: the player has to say yes first."""


def _check_model(client: Any, online: bool) -> bool:
    """True when the model runs on this PC. An unknown place counts as online."""
    from ..ai_training.gateway import LOCAL_SOURCES

    name = client.cfg.model
    entry = next((m for m in client.list_models() if m.get("id") == name), None)
    if entry is None:
        raise ValueError(f"{name} is not in OllaBridge's list any more. Choose another one in Settings → AI Teacher.")  # fmt: skip
    local = str(entry.get("source") or entry.get("x_source") or "") in LOCAL_SOURCES
    if not local and not online:
        raise OnlineModel(f"{name} runs on the internet, not on this PC.")
    return local


ELGATO = "4K Capture Utility"
ELGATO_WAIT = "Elgato's own app is using the card. Click its window and I read from there, or close it and start again."  # fmt: skip


def _console(sel: Dict[str, Any]) -> Tuple[Callable[[], Tuple[Any, str]], Callable[[], None]]:  # fmt: skip
    """The card itself. If Elgato's app holds it, read the picture that app shows, without its own buttons."""
    from ..platform_bridge.frame_source import CaptureError

    try:
        return _card(sel)
    except CaptureError:
        look, close = _window(ELGATO)

    def cut():
        image, _ = look()
        if image is None:
            return None, ELGATO_WAIT
        h = image.shape[0]
        return image[round(h * 0.05) : round(h * 0.93)], ""

    return cut, close


def _local_reader(
    data_root: Path, online: bool = False
) -> Callable[[Any], Optional[Reading]]:
    """The player's own local model (Settings → AI Teacher). A client answers 500 times; then a new one is made."""
    from ..ai_training import teacher
    from ..ai_training.gateway import GatewayConfig, OllaBridgeClient

    model = teacher.load_prefs(data_root)["local_model"]
    if not model:
        raise ValueError(NO_MODEL)

    def make():
        return OllaBridgeClient(
            GatewayConfig("local", teacher.local_endpoint()["base_url"], model,
                          api_key=os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_KEY", ""),
                          max_requests=500, max_image_bytes=6_000_000, timeout_s=120)
        )  # fmt: skip

    now = [make(), 0]
    local = _check_model(now[0], online)

    def read(image):
        if now[1] >= 450:
            now[:] = [make(), 0]
        now[1] += 1
        return reader(now[0])(image)

    read.online = not local  # the screen says so while it reads
    return read


class MissionWatch:
    """One watch at a time in the background; the screen asks ``status()``."""

    def __init__(
        self,
        data_root: Path,
        look_factory: Optional[Callable[[Dict[str, Any], str], Any]] = None,
        read_factory: Optional[Callable[[Path, bool], Callable[[Any], Any]]] = None,
        every: float = EVERY_S,
    ) -> None:
        self.root = Path(data_root)
        self._look_factory, self._read_factory = look_factory, read_factory or _local_reader  # fmt: skip
        self._every = every
        self._stop, self._lock = threading.Event(), threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self.state: Dict[str, Any] = {"state": "idle"}

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> Dict[str, Any]:
        from ..ai_training import teacher
        from ..platform_bridge.capture_devices import load_selection

        with self._lock:
            out = dict(self.state)
        sel = load_selection(self.root)
        out["source"] = {"kind": "card", "name": sel.get("name") or "capture card"} if sel.get("kind") == "uvc" else {"kind": "window"}  # fmt: skip
        out["model"] = teacher.load_prefs(self.root)["local_model"]
        return out

    def _set(self, **kw: Any) -> None:
        with self._lock:
            self.state.update(kw)

    def start(
        self, window: str = "", minutes: float = 60, online: bool = False
    ) -> Dict[str, Any]:
        from ..ai_training.gateway import GatewayError
        from ..platform_bridge.capture_devices import load_selection

        if self.busy():
            raise RuntimeError("already reading: press ■ Stop first")
        sel, window = load_selection(self.root), (window or "").strip()
        if sel.get("kind") != "uvc" and len(window) < 2:
            raise ValueError("type part of your game window's name")
        try:
            read = self._read_factory(self.root, online)
        except (
            OnlineModel
        ):  # a PermissionError is an OSError too: keep the question apart
            raise
        except (GatewayError, OSError) as e:
            raise ValueError(_plain(e)) from e
        if self.busy():  # two clicks at the same moment
            raise RuntimeError("already reading: press ■ Stop first")
        self._stop = stop = (
            threading.Event()
        )  # one per session: an old reader can never wake up again
        self.state = {"state": "starting", "pictures": 0, "said": [], "done": [], "objective": None, "mission": None, "scene": "unknown", "online": bool(getattr(read, "online", False))}  # fmt: skip
        self._thread = threading.Thread(target=self._run, args=(sel, window, read, max(1.0, min(float(minutes), MAX_MINUTES)), stop), daemon=True)  # fmt: skip
        self._thread.start()
        return self.status()

    def stop(self) -> Dict[str, Any]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        return self.status()

    def _run(self, sel: Dict[str, Any], window: str, read: Any, minutes: float, stop: threading.Event) -> None:  # fmt: skip
        close: Callable[[], None] = lambda: None  # noqa: E731
        fresh: Dict[str, Any] = {"image": None}
        wake = threading.Event()
        trouble: list = []

        def show(**kw: Any) -> None:
            if self._stop is stop:  # an older session must not write over a newer one
                self._set(**kw)

        def read_on() -> None:
            """Reading takes seconds; the card is emptied meanwhile, so the next picture is always the newest one."""
            log, last, spent, n, bad = MissionLog(), None, deque(maxlen=20), 0, 0
            while not stop.is_set():
                if not wake.wait(0.2):
                    continue
                wake.clear()
                image = fresh["image"]
                if image is None:
                    continue
                image = shrink(image)
                if not changed(last, image):
                    stop.wait(0.2)
                    continue
                if stop.is_set():  # nothing is sent after ■ Stop
                    return
                t = time.monotonic()
                try:
                    got = read(image)
                except Exception as e:  # noqa: BLE001 - shown to the player
                    trouble.append(e)
                    stop.set()
                    return
                if stop.is_set():
                    return
                last, n, bad = image, n + 1, bad + (got is None)
                spent.append(time.monotonic() - t)
                log.add(got)
                show(pictures=n, not_readable=bad, seconds=round(statistics.median(spent), 1),
                          objective=log.objective, mission=log.mission, done=log.done[-20:], said=log.said[-6:],
                          scene=got.scene if got else "unknown", button=got.button if got else None)  # fmt: skip
                stop.wait(max(0.0, self._every - (time.monotonic() - t)))

        worker = threading.Thread(target=read_on, daemon=True)
        why = "time limit reached"
        try:
            if self._look_factory is not None:
                look, close = self._look_factory(sel, window)
            else:
                look, close = _console(sel) if sel.get("kind") == "uvc" else _window(window)  # fmt: skip
            worker.start()
            end = time.monotonic() + minutes * 60
            while not stop.is_set() and time.monotonic() < end:
                image, reason = look()
                fresh["image"] = image
                if image is None:
                    show(state="paused", why=reason or "no picture")
                    stop.wait(0.2)
                else:
                    wake.set()
                    show(state="reading", why="")
            if trouble:
                raise trouble[0]
            if stop.is_set():
                why = "stopped"
            show(state="stopped", why=why)
        except Exception as e:  # noqa: BLE001 - shown to the player
            show(state="error", why=_plain(e))
        finally:
            stop.set()
            try:
                close()
            except Exception:  # noqa: BLE001
                pass
            if (
                worker.is_alive()
            ):  # at most one answer is still on its way; it is thrown away
                worker.join(timeout=3)


def _plain(e: Exception) -> str:
    from ..ai_training.gateway import GatewayError
    from ..ai_training.teacher import describe_error

    if isinstance(e, GatewayError):
        return describe_error(e)
    if isinstance(e, OSError):
        return "OllaBridge Local is not answering. Is it running? " + str(e)[:120]  # fmt: skip
    return str(e) or type(e).__name__
