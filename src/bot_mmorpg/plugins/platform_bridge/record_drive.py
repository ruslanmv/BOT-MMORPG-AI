"""Where new recordings go: this PC as always, or a drive the player picked in Settings (USB 3 or external SSD).

Additive on purpose. Nothing is ever moved or deleted. Recordings on a drive picked earlier stay listed while it is plugged in.
Without the drive (unplugged, full, another stick under the same letter) new recordings go to the usual folder and ``why`` says so.
The player picks from the drives this PC reports; a free path is never accepted.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

FOLDER = "BOT-MMORPG-AI-recordings"
MARK = (
    ".botmmo-recordings.json"  # tells our drive from another one under the same letter
)
MIN_FREE = 5 * 1000**3


def _file(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "recordings_drive.json"


def _load(data_root: Path) -> Dict[str, Any]:
    try:
        d = json.loads(_file(data_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _windows_drives() -> List[Dict[str, str]]:
    import ctypes

    k = ctypes.windll.kernel32  # type: ignore[attr-defined]
    k.SetErrorMode(1)  # an empty card reader must not open a message box
    system = os.environ.get("SystemDrive", "C:").upper()
    out = []
    for i in range(26):
        letter = f"{chr(65 + i)}:"
        kind = (
            k.GetDriveTypeW(letter + "\\") if k.GetLogicalDrives() >> i & 1 else 0
        )  # 2: removable, 3: fixed (many USB SSDs too)
        if kind not in (2, 3) or letter == system:
            continue
        name = ctypes.create_unicode_buffer(261)
        k.GetVolumeInformationW(letter + "\\", name, 261, None, None, None, None, 0)
        out.append({"id": letter, "path": letter + "\\", "label": name.value})
    return out


def _other_drives() -> List[Dict[str, str]]:
    if sys.platform == "darwin":
        found = [p for p in Path("/Volumes").glob("*") if not p.is_symlink()]
    else:
        try:
            lines = Path("/proc/mounts").read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        found = [Path(line.split()[1].replace("\\040", " ")) for line in lines]
        found = [p for p in found if str(p).startswith(("/media/", "/run/media/", "/mnt/"))]  # fmt: skip
    return [{"id": str(p), "path": str(p), "label": p.name} for p in found]


def drives(find: Optional[Callable[[], List[Dict[str, str]]]] = None) -> List[Dict[str, Any]]:  # fmt: skip
    """The drives this PC reports now, without the one Windows is on, with their free space."""
    find = find or (_windows_drives if os.name == "nt" else _other_drives)
    out = []
    for d in find():
        try:
            u = shutil.disk_usage(d["path"])
        except OSError:
            continue  # a card reader without a card
        if u.total:
            out.append({**d, "free": u.free, "total": u.total})
    return out


def _ours(folder: Path, mark: str) -> bool:
    try:
        return json.loads((folder / MARK).read_text(encoding="utf-8"))["id"] == mark
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _known(data_root: Path) -> List[Dict[str, str]]:
    rows = _load(data_root).get("known")
    return [r for r in rows if isinstance(r, dict) and r.get("folder") and r.get("mark")] if isinstance(rows, list) else []  # fmt: skip


def _save(data_root: Path, s: Dict[str, Any]) -> None:
    f = _file(data_root)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(s), encoding="utf-8")
    os.replace(str(tmp), str(f))


def _follow(data_root: Path, find=None) -> None:
    """The same drive under another letter (USB drives do that): found by our mark, and the new place is written down."""
    rows = _known(data_root)
    lost = [r for r in rows if not _ours(Path(r["folder"]), r["mark"])]
    if not lost:
        return
    here = [Path(d["path"]) / FOLDER for d in drives(find)]
    moved = False
    for r in lost:
        for f in here:
            if _ours(f, r["mark"]):
                r["folder"], moved = str(f), True
    if moved:
        try:
            _save(data_root, {**_load(data_root), "known": rows})
        except OSError:
            pass


def roots(data_root: Path) -> List[Path]:
    """Everywhere recordings may be now: the usual place first, then every drive picked so far that is plugged in."""
    _follow(data_root)
    return [Path(data_root)] + [Path(r["folder"]) for r in _known(data_root) if _ours(Path(r["folder"]), r["mark"])]  # fmt: skip


def status(data_root: Path, find=None) -> Dict[str, Any]:
    """What the player chose, where the next recording really goes, and why that is not the drive when it is not."""
    _follow(data_root, find)
    s = _load(data_root)
    out: Dict[str, Any] = {"selected": s.get("selected"), "save_to": str(data_root), "on_drive": False, "why": ""}  # fmt: skip
    if not s.get("selected"):
        return out
    now = next((r for r in _known(data_root) if r["mark"] == s.get("mark")), None)
    folder = Path(now["folder"]) if now else None
    if folder is None or not _ours(folder, now["mark"]):
        out["why"] = f"The drive {s['selected']} is not plugged in. Recordings go to this PC until it is back."  # fmt: skip
        return out
    try:
        free = shutil.disk_usage(folder).free
        probe = folder / f".write_{uuid.uuid4().hex}"
        probe.write_bytes(b"ok")
        probe.unlink()
    except OSError:
        out["why"] = f"The drive {s['selected']} cannot be written to. Recordings go to this PC."  # fmt: skip
        return out
    if free < MIN_FREE:
        out["why"] = f"The drive {s['selected']} is almost full. Recordings go to this PC."  # fmt: skip
        return out
    return {**out, "save_to": str(folder), "on_drive": True, "free": free}


def select(data_root: Path, drive_id: Optional[str], find=None) -> Dict[str, Any]:
    """Pick one of the drives in the list, or None for this PC. Makes our own folder there; touches nothing else."""
    s = {"selected": None, "mark": None, "known": _known(data_root)}
    if drive_id:
        d = next((d for d in drives(find) if d["id"] == drive_id), None)
        if d is None:
            raise ValueError("This drive is not in the list any more. Plug it in and press Refresh.")  # fmt: skip
        if d["free"] < MIN_FREE:
            raise ValueError("This drive has less than 5 GB free. Pick another one.")
        folder = Path(d["path"]) / FOLDER
        try:
            (folder / "datasets").mkdir(parents=True, exist_ok=True)
            try:
                mark = str(json.loads((folder / MARK).read_text(encoding="utf-8"))["id"])  # fmt: skip
            except (OSError, ValueError, KeyError, TypeError):
                mark = uuid.uuid4().hex
                (folder / MARK).write_text(json.dumps({"id": mark}), encoding="utf-8")
        except OSError as e:
            raise ValueError(f"Cannot write to this drive ({e.strerror or e}). Is it write-protected?") from e  # fmt: skip
        s["known"] = [r for r in s["known"] if r["mark"] != mark and r["folder"] != str(folder)] + [{"folder": str(folder), "mark": mark}]  # fmt: skip
        s.update(selected=(d["label"] + " " if d["label"] else "") + f"({drive_id})", mark=mark)  # fmt: skip
    _save(data_root, s)
    return status(data_root, find)


def find_recording(data_root: Path, game_id: str, name: str) -> Optional[Path]:
    """The folder of one recording, wherever it is; None when it is nowhere (or its drive is not plugged in)."""
    if not name or any(c in f"{game_id}{name}" for c in '/\\:') or ".." in (game_id, name):  # fmt: skip
        return None
    return next((p for r in roots(data_root) if (p := r / "datasets" / game_id / name).is_dir()), None)  # fmt: skip
