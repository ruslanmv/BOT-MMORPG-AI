"""Frame sources: one interface for HDMI capture, windows and the simulator.

Every source yields ``Frame`` objects with a monotonic timestamp. A shared
``FrameHealth`` monitor flags black frames, stale (frozen) frames, resolution
changes and disconnects so a capture problem surfaces as a blocker rather
than silently producing garbage training data.

Only observation happens here. No source writes to a device, sends input or
opens a control channel.

Hardware note: ``UVCCaptureSource`` uses OpenCV's VideoCapture, which is how
UVC capture cards (most Elgato models) and OBS Virtual Camera appear to the
OS. It has *not* been tested against real hardware in this repository; the
capability stays "declared" until a session's health check passes.
"""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Iterator

import numpy as np

from .capture_lock import CaptureLock, DeviceBusy


@dataclass
class Frame:
    image: np.ndarray  # (H, W, 3) uint8 RGB
    t_monotonic: float
    index: int


class CaptureError(RuntimeError):
    pass


class DeviceBusyError(CaptureError):
    pass


# Process-wide ownership so the same capture card is never opened twice
# (e.g. by the Premium wizard and the Teach tab at the same time), plus the
# shared cross-application lock (capture-ownership/1, see capture_lock.py) so
# BOT-MMORPG-AI and GamePilot never open the same card at once.
_OWNERS: dict[str, str] = {}
_OWNERS_LOCK = threading.Lock()
_OS_LOCKS: dict[str, CaptureLock] = {}


def _contract_key(device_key: str) -> str | None:
    kind, _, index = device_key.partition(":")
    return f"uvc-{index}" if kind == "uvc" and index.isdigit() else None


def claim_device(device_key: str, owner: str) -> None:
    with _OWNERS_LOCK:
        cur = _OWNERS.get(device_key)
        if cur is not None and cur != owner:
            raise DeviceBusyError(f"{device_key} is already open by {cur}")
        key = _contract_key(device_key)
        if key is not None and device_key not in _OS_LOCKS:
            lock = CaptureLock(key, app="BOT-MMORPG-AI", owner=owner)
            try:
                lock.acquire()
            except DeviceBusy as e:
                who = e.holder.get("app") or "another application"
                raise DeviceBusyError(
                    f"{device_key} is in use by {who}; close it there or share it "
                    "through OBS Virtual Camera"
                ) from e
            _OS_LOCKS[device_key] = lock
        _OWNERS[device_key] = owner


def release_device(device_key: str, owner: str) -> None:
    with _OWNERS_LOCK:
        if _OWNERS.get(device_key) == owner:
            del _OWNERS[device_key]
            lock = _OS_LOCKS.pop(device_key, None)
            if lock is not None:
                lock.release()


@dataclass
class HealthReport:
    frames: int = 0
    black: int = 0
    stale: int = 0
    resolution_changes: int = 0
    disconnected: bool = False
    issues: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return self.frames > 0 and not self.disconnected and not self.issues

    def to_dict(self) -> dict:
        return {
            "frames": self.frames,
            "black": self.black,
            "stale": self.stale,
            "resolution_changes": self.resolution_changes,
            "disconnected": self.disconnected,
            "issues": list(self.issues),
            "healthy": self.healthy,
        }


class FrameHealth:
    """Streaming checks over consecutive frames."""

    def __init__(self, black_threshold: float = 4.0, stale_limit: int = 30) -> None:
        self.black_threshold = black_threshold
        self.stale_limit = stale_limit
        self._last: np.ndarray | None = None
        self._same_run = 0
        self._shape: tuple[int, ...] | None = None
        self.report = HealthReport()

    def observe(self, frame: Frame | None) -> None:
        r = self.report
        if frame is None:
            r.disconnected = True
            _add(r.issues, "Source disconnected or returned no frame.")
            return
        img = frame.image
        if img.ndim != 3 or img.shape[2] != 3 or img.dtype != np.uint8:
            _add(r.issues, f"Unexpected frame format {img.shape} {img.dtype}.")
            return
        r.frames += 1
        if float(img.mean()) < self.black_threshold:
            r.black += 1
        if self._shape is not None and img.shape != self._shape:
            r.resolution_changes += 1
            _add(r.issues, "Resolution changed during capture.")
        self._shape = img.shape
        if (
            self._last is not None
            and img.shape == self._last.shape
            and np.array_equal(img, self._last)
        ):
            self._same_run += 1
            if self._same_run >= self.stale_limit:
                r.stale += 1
                _add(r.issues, f"Frozen/stale video for {self.stale_limit}+ frames.")
        else:
            self._same_run = 0
        self._last = img
        if r.frames >= 10 and r.black / r.frames > 0.9:
            _add(
                r.issues, "Mostly black frames (check cable, input or console output)."
            )


def _add(lst: list[str], msg: str) -> None:
    if msg not in lst:
        lst.append(msg)


class FrameSource:
    """Base class. Subclasses implement ``_read`` and optionally open/close."""

    source_kind = "base"

    def __init__(self, max_buffer: int = 8) -> None:
        self._buffer: deque[Frame] = deque(maxlen=max_buffer)
        self._index = 0
        self.health = FrameHealth()
        self._open = False

    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        self._open = False
        self._buffer.clear()

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _read(self) -> np.ndarray | None:  # pragma: no cover - abstract
        raise NotImplementedError

    def read(self) -> Frame | None:
        if not self._open:
            raise CaptureError("source is not open")
        img = self._read()
        frame = None
        if img is not None:
            frame = Frame(img, time.monotonic(), self._index)
            self._index += 1
            self._buffer.append(frame)
        self.health.observe(frame)
        return frame

    def frames(self, n: int) -> Iterator[Frame]:
        for _ in range(int(n)):
            f = self.read()
            if f is None:
                return
            yield f


class SyntheticFrameSource(FrameSource):
    """Deterministic fixture source for tests and the offline Quick preset."""

    source_kind = "synthetic"

    def __init__(
        self, size=(64, 64), seed: int = 0, mode: str = "moving", n_frames: int = 10_000
    ):
        super().__init__()
        self.size = size
        self.mode = mode  # "moving" | "black" | "frozen"
        self.n_frames = n_frames
        self._rng = np.random.default_rng(seed)

    def _read(self) -> np.ndarray | None:
        if self._index >= self.n_frames:
            return None
        h, w = self.size
        if self.mode == "black":
            return np.zeros((h, w, 3), np.uint8)
        if self.mode == "frozen":
            return np.full((h, w, 3), 90, np.uint8)
        img = self._rng.integers(0, 40, size=(h, w, 3), dtype=np.uint8)
        x = (self._index * 3) % w
        img[:, x : x + 4] = 220
        return img


class SimulatorFrameSource(FrameSource):
    source_kind = "simulator"

    def __init__(self, sim) -> None:
        super().__init__()
        self.sim = sim

    def _read(self) -> np.ndarray | None:
        return self.sim.render()


def _default_opener(index: int):
    """On Windows, DirectShow first: its device numbers match the names listed
    in Settings (pygrabber). Media Foundation numbers devices in another order,
    so it is only the fallback when that cannot open the wrong one (a webcam
    instead of the card). OpenCV's default backend elsewhere."""
    import cv2

    from .capture_devices import capture_card_rank, device_names

    if sys.platform != "win32":
        return cv2.VideoCapture(index)
    known = device_names()
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF)[: 1 if len(known) > 1 else 2]:
        cap = cv2.VideoCapture(index, backend)
        if cap is not None and cap.isOpened():
            if not known or (index < len(known) and capture_card_rank(known[index]) > 0):  # fmt: skip
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)  # OpenCV asks for 640x480
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
            return cap
        if cap is not None:
            cap.release()
    return None


class UVCCaptureSource(FrameSource):
    """OS video device (UVC capture card or OBS Virtual Camera). Read-only.

    ``opener`` is injectable for tests; production uses ``cv2.VideoCapture``.
    """

    source_kind = "uvc_capture"

    def __init__(
        self,
        device_index: int,
        owner: str = "premium",
        opener: Callable | None = None,
    ):
        super().__init__()
        if not isinstance(device_index, int) or device_index < 0:
            raise ValueError("device_index must be a non-negative int")
        self.device_index = device_index
        self.owner = owner
        self._opener = opener
        self._cap = None
        self._key = f"uvc:{device_index}"

    def open(self) -> None:
        claim_device(self._key, self.owner)
        try:
            if self._opener is None:
                self._opener = _default_opener
            self._cap = self._opener(self.device_index)
            if self._cap is None or not self._cap.isOpened():
                raise CaptureError(f"could not open video device {self.device_index}")
        except Exception:
            release_device(self._key, self.owner)
            raise
        super().open()

    def close(self) -> None:
        try:
            if self._cap is not None:
                self._cap.release()
        finally:
            self._cap = None
            release_device(self._key, self.owner)
            super().close()

    def _read(self) -> np.ndarray | None:
        ok, bgr = self._cap.read()
        if not ok or bgr is None:
            return None
        return np.ascontiguousarray(bgr[..., ::-1])  # BGR -> RGB


class WindowCaptureSource(FrameSource):
    """A user-selected window region via the existing grabscreen module."""

    source_kind = "window_capture"

    def __init__(self, region: tuple[int, int, int, int], grab: Callable | None = None):
        super().__init__()
        self.region = tuple(int(v) for v in region)
        if (
            len(self.region) != 4
            or self.region[2] <= self.region[0]
            or self.region[3] <= self.region[1]
        ):
            raise ValueError("region must be (left, top, right, bottom)")
        self._grab = grab

    def _read(self) -> np.ndarray | None:
        if self._grab is None:
            from bot_mmorpg.scripts.grabscreen import grab_screen

            self._grab = grab_screen
        img = self._grab(region=self.region)
        if img is None:
            return None
        img = np.asarray(img)
        if img.ndim == 3 and img.shape[2] == 4:
            img = img[..., :3]
        return img.astype(np.uint8, copy=False)


def primary_screen_region() -> tuple[int, int, int, int]:
    """The main screen as (left, top, right, bottom) with right/bottom INCLUSIVE, as grab_screen expects.

    grab_screen adds 1 to right/bottom, so a fixed (0, 0, 1920, 1080) asked for 1921x1081 pixels and failed on a
    1920x1080 screen (and on any smaller one). Falls back to 1920x1080 when the screen size cannot be read."""
    try:
        import mss

        with mss.mss() as m:
            mon = m.monitors[1] if len(m.monitors) > 1 else m.monitors[0]
            left, top = int(mon["left"]), int(mon["top"])
            return (
                left,
                top,
                left + int(mon["width"]) - 1,
                top + int(mon["height"]) - 1,
            )
    except Exception:  # noqa: BLE001 - no display library or no screen: keep a sane default
        return (0, 0, 1919, 1079)


def check_source(source: FrameSource, n: int = 30) -> HealthReport:
    """Open, read ``n`` frames, close. Used by preflight."""
    with source:
        for _ in source.frames(n):
            pass
    return source.health.report
