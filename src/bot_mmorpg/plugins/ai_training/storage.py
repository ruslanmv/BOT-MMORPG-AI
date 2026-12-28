"""Recordings drive: an optional folder (for example on a USB3 or SSD drive) for NEW recordings.

Purely additive. When nothing is chosen, recordings go to ``<data_root>/premium/datasets`` exactly as before.
When a folder is chosen, new recordings go to ``<folder>/datasets``. Nothing is ever moved or deleted:
old recordings stay where they are and are still found (the normal folder is always searched first).
If the chosen drive is unplugged, recording falls back to the normal folder and :func:`status` says so.

Stdlib only. The settings file is ``<data_root>/premium/storage.json``: ``{"recordings_dir": "<absolute path>"}``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SETTINGS_FILE = "storage.json"
MIN_FREE_GB = 2.0
_GB = 1024**3
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")  # same as dataset.safe_id


class StorageError(ValueError):
    """A folder that can't be used. The message is shown to the player as it is."""


def default_root(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "datasets"


def _settings_path(data_root: Path) -> Path:
    return Path(data_root) / "premium" / SETTINGS_FILE


def load(data_root: Path) -> Dict[str, Any]:
    """The saved choice: ``{"recordings_dir": "..."}``, or ``{}`` when nothing is chosen."""
    try:
        d = json.loads(_settings_path(data_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    folder = d.get("recordings_dir") if isinstance(d, dict) else None
    return {"recordings_dir": folder} if isinstance(folder, str) and folder else {}


def _norm(p: Path) -> str:
    try:
        p = p.resolve()
    except OSError:
        p = Path(os.path.abspath(str(p)))
    return os.path.normcase(str(p))


def _inside(child: Path, parent: Path) -> bool:
    c, p = _norm(child), _norm(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:  # different drives on Windows
        return False


def _system_folders() -> List[Path]:
    if os.name == "nt":
        env = os.environ
        names = [env.get("SystemRoot") or env.get("windir") or r"C:\Windows",
                 env.get("ProgramFiles") or r"C:\Program Files",
                 env.get("ProgramFiles(x86)") or r"C:\Program Files (x86)",
                 env.get("ProgramData") or r"C:\ProgramData"]  # fmt: skip
    else:
        names = ["/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/sbin", "/sys", "/usr",
                 "/System", "/Library", "/private/etc"]  # fmt: skip
    return [Path(n) for n in names if n]


def _free_gb(folder: Path) -> float:
    try:
        return round(shutil.disk_usage(str(folder)).free / _GB, 1)
    except OSError:
        return 0.0


def _can_write(folder: Path) -> bool:
    """A tiny test file can be written and removed (our own file only)."""
    test = folder / f".botmmo-write-test-{os.getpid()}"
    try:
        test.write_bytes(b"ok")
        test.unlink()
        return True
    except OSError:
        try:
            if test.exists():
                test.unlink()
        except OSError:
            pass
        return False


def validate(data_root: Path, path: Any) -> Path:
    """Check a folder the player picked. Returns it, or raises StorageError with a short, plain reason."""
    if not isinstance(path, str) or not path.strip():
        raise StorageError("Please type a folder, for example E:\\botmmo-recordings.")
    folder = Path(path.strip())
    if not folder.is_absolute():
        raise StorageError("Please give the full folder path, starting with the drive, for example E:\\botmmo-recordings.")  # fmt: skip
    if os.name != "nt" and _norm(folder) == _norm(Path("/")):
        raise StorageError("Please pick a folder, not the whole disk.")
    for sys_dir in _system_folders():
        if _inside(folder, sys_dir):
            raise StorageError("That is a system folder. Please pick another folder, for example on a USB drive.")  # fmt: skip
    normal = default_root(data_root)
    if _inside(folder, normal) or _norm(folder / "datasets") == _norm(normal):
        raise StorageError(
            "That is the normal recordings folder. Use 'Back to default' instead."
        )
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise StorageError(
            "This folder can't be made. Is the drive plugged in?"
        ) from None
    if not folder.is_dir():
        raise StorageError("That is a file, not a folder. Please pick a folder.")
    if not _can_write(folder):
        raise StorageError(
            "The app can't save files there. The drive may be locked or read-only."
        )
    free = _free_gb(folder)
    if free < MIN_FREE_GB:
        raise StorageError(f"Not enough space: only {free} GB free. At least {MIN_FREE_GB:g} GB is needed.")  # fmt: skip
    return folder


def choose(data_root: Path, path: Optional[str]) -> Dict[str, Any]:
    """Save the player's choice (``None`` = back to the normal folder). Moves and deletes nothing."""
    settings = _settings_path(data_root)
    settings.parent.mkdir(parents=True, exist_ok=True)
    if path is None or (isinstance(path, str) and not path.strip()):
        data: Dict[str, Any] = {}
    else:
        data = {"recordings_dir": str(validate(data_root, path))}
    tmp = settings.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(settings))
    return status(data_root)


def _chosen_root(data_root: Path) -> Optional[Path]:
    folder = load(data_root).get("recordings_dir")
    return Path(folder) / "datasets" if folder else None


def _usable(root: Path) -> bool:
    try:
        if (
            not root.parent.is_dir()
        ):  # the drive is unplugged: never re-create the folder elsewhere
            return False
        root.mkdir(exist_ok=True)
    except OSError:
        return False
    return _can_write(root)


def write_root(data_root: Path) -> Path:
    """Where a NEW recording is saved: the chosen drive when it is there and writable, otherwise the normal folder."""
    chosen = _chosen_root(data_root)
    if chosen is not None and _usable(chosen):
        return chosen
    return default_root(data_root)


def read_roots(data_root: Path) -> List[Path]:
    """Every folder with recordings that exists now: the normal folder first, then the chosen one."""
    out: List[Path] = []
    seen = set()
    for root in (default_root(data_root), _chosen_root(data_root)):
        if root is None:
            continue
        try:
            ok = root.is_dir()
        except OSError:
            ok = False
        key = _norm(root)
        if ok and key not in seen:
            seen.add(key)
            out.append(root)
    return out


def find(data_root: Path, dataset_id: str) -> Path:
    """The folder of one recording, wherever it is (normal folder first); a new id goes to :func:`write_root`."""
    if (
        not isinstance(dataset_id, str)
        or not _ID_RE.match(dataset_id)
        or ".." in dataset_id
    ):
        return default_root(data_root) / str(
            dataset_id
        )  # the caller's own id check refuses it as before
    for root in read_roots(data_root):
        if (root / dataset_id).is_dir():
            return root / dataset_id
    return write_root(data_root) / dataset_id


def root_of(data_root: Path, dataset_id: str) -> Path:
    """The recordings folder that holds (or will hold) ``dataset_id``."""
    return find(data_root, dataset_id).parent


def status(data_root: Path) -> Dict[str, Any]:
    chosen = load(data_root).get("recordings_dir")
    active = write_root(data_root)
    reachable = True
    if chosen is None:
        note = "New recordings are saved in the normal app folder."
    elif _norm(active) == _norm(default_root(data_root)):
        reachable = False
        note = "The chosen drive can't be reached (unplugged?). New recordings go to the normal app folder for now."  # fmt: skip
    else:
        note = "New recordings are saved on the chosen drive. Old recordings stay where they are."
    probe = next(
        (p for p in (active, active.parent, Path(data_root)) if p.is_dir()), active
    )
    return {
        "chosen": chosen,
        "active": str(active),
        "default": str(default_root(data_root)),
        "reachable": reachable,
        "free_gb": _free_gb(probe),
        "min_free_gb": MIN_FREE_GB,
        "note": note,
    }


# ---- drives on this PC (names and free space only; never their files) ----
_KINDS_WIN = {2: "removable", 3: "fixed", 4: "network", 6: "fixed"}


def _drives_windows() -> List[Dict[str, Any]]:
    import ctypes

    k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    old = k32.SetErrorMode(1)  # no "insert a disk" pop-ups for empty card readers
    out = []
    try:
        mask = k32.GetLogicalDrives()
        for i in range(26):
            if not mask & (1 << i):
                continue
            root = f"{chr(65 + i)}:\\"
            kind = _KINDS_WIN.get(k32.GetDriveTypeW(ctypes.c_wchar_p(root)))
            if kind is None:  # no root, CD/DVD or unknown
                continue
            try:
                usage = shutil.disk_usage(root)
            except OSError:
                continue  # no media
            buf = ctypes.create_unicode_buffer(261)
            ok = k32.GetVolumeInformationW(ctypes.c_wchar_p(root), buf, 261, None, None, None, None, 0)  # fmt: skip
            out.append({"path": root, "label": buf.value if ok else "", "kind": kind,
                        "free_gb": round(usage.free / _GB, 1), "total_gb": round(usage.total / _GB, 1)})  # fmt: skip
    finally:
        k32.SetErrorMode(old)
    return out


def _drives_posix() -> List[Dict[str, Any]]:
    candidates = [(Path("/"), "fixed")]
    for base in (
        "/media",
        "/mnt",
        "/Volumes",
        f"/run/media/{os.environ.get('USER', '')}",
    ):
        b = Path(base)
        try:
            kids = sorted(p for p in b.iterdir() if p.is_dir()) if b.is_dir() else []
        except OSError:
            kids = []
        for p in kids:
            if base == "/media" and not os.path.ismount(
                str(p)
            ):  # /media/<user>/<drive>
                try:
                    candidates += [
                        (q, "removable")
                        for q in sorted(p.iterdir())
                        if os.path.ismount(str(q))
                    ]
                except OSError:
                    pass
                continue
            candidates.append((p, "fixed" if base == "/mnt" else "removable"))
    out, seen = [], set()
    for path, kind in candidates:
        try:
            dev = os.stat(str(path)).st_dev
            usage = shutil.disk_usage(str(path))
        except OSError:
            continue
        if dev in seen:
            continue
        seen.add(dev)
        out.append({"path": str(path), "label": path.name or "system", "kind": kind,
                    "free_gb": round(usage.free / _GB, 1), "total_gb": round(usage.total / _GB, 1)})  # fmt: skip
    return out


def drives() -> List[Dict[str, Any]]:
    """Drives present now: ``{path, label, kind, free_gb, total_gb}``. Never lists what is on them."""
    try:
        return _drives_windows() if sys.platform == "win32" else _drives_posix()
    except Exception:  # noqa: BLE001 - a missing drive API must never break Settings
        return []
