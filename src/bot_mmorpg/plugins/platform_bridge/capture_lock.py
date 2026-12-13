"""capture-ownership/1 — one owner per capture device across applications.

GamePilot and BOT-MMORPG-AI ship identical copies of this module so that the two
apps never open the same capture card at the same time. Keep the copies in sync;
the contract is versioned by ``CONTRACT``.

Contract:
- Lock directory: ``$GAMECAPTURE_LOCK_DIR`` if set; otherwise
  ``%LOCALAPPDATA%\\GameCaptureLocks`` on Windows and ``~/.cache/gamecapture-locks``
  elsewhere. Per user; both apps run as the same user.
- Device key: ``uvc-<index>`` for an OS video device (OpenCV index).
- Lock file ``<key>.lock``: exclusive, non-blocking OS lock held for as long as the
  device is open. Windows: ``msvcrt.locking`` on byte 0. Elsewhere: ``fcntl.flock``.
  The OS drops the lock if the process dies, so a crash never leaves a card stuck.
- Owner note ``<key>.owner.json`` (informational only, never trusted for locking):
  ``{"contract", "app", "owner", "pid", "since"}``.

Stdlib only. Apache-2.0, (c) the GamePilot / BOT-MMORPG-AI authors.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

CONTRACT = "capture-ownership/1"


class DeviceBusy(RuntimeError):
    """Another process holds the device. ``holder`` is the owner note, if readable."""

    def __init__(self, key: str, holder: dict | None):
        self.key = key
        self.holder = holder or {}
        who = self.holder.get("app") or "another application"
        super().__init__(f"{key} is in use by {who}")


def lock_dir() -> Path:
    env = os.environ.get("GAMECAPTURE_LOCK_DIR")
    if env:
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "GameCaptureLocks"
    return Path.home() / ".cache" / "gamecapture-locks"


def safe_key(key: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in key)[:80]


def _lock(fh) -> None:
    if sys.platform == "win32":
        import msvcrt

        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh) -> None:
    if sys.platform == "win32":
        import msvcrt

        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_owner(key: str) -> dict | None:
    try:
        note = lock_dir() / f"{safe_key(key)}.owner.json"
        data = json.loads(note.read_text("utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


class CaptureLock:
    """Cross-process exclusive claim on one device key."""

    def __init__(self, key: str, app: str, owner: str = ""):
        self.key = safe_key(key)
        self.app = app
        self.owner = owner
        self._fh = None

    @property
    def held(self) -> bool:
        return self._fh is not None

    def acquire(self) -> None:
        if self._fh is not None:
            return
        d = lock_dir()
        d.mkdir(parents=True, exist_ok=True)
        # Held open while the device is open.
        fh = open(d / f"{self.key}.lock", "a+b")  # noqa: SIM115
        try:
            _lock(fh)
        except OSError as e:
            fh.close()
            raise DeviceBusy(self.key, read_owner(self.key)) from e
        self._fh = fh
        note = {
            "contract": CONTRACT,
            "app": self.app,
            "owner": self.owner,
            "pid": os.getpid(),
            "since": time.time(),
        }
        try:
            (d / f"{self.key}.owner.json").write_text(json.dumps(note), "utf-8")
        except OSError:
            pass  # the note is informational; the OS lock is what counts

    def release(self) -> None:
        fh, self._fh = self._fh, None
        if fh is None:
            return
        try:
            note = lock_dir() / f"{self.key}.owner.json"
            if (read_owner(self.key) or {}).get("pid") == os.getpid():
                note.unlink(missing_ok=True)
        except OSError:
            pass
        try:
            _unlock(fh)
        finally:
            fh.close()
