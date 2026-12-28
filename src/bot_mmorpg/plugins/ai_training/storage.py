"""Where Premium recordings are: ``<data_root>/premium/datasets`` as always, or the drive picked in Settings -> Recordings.

The choice itself (which drive, is it really that one, has it room) is made in one place for the whole app:
``platform_bridge/record_drive.py``. Here is only where Premium's own recordings lie on it. Nothing is moved or deleted; the normal
folder is always searched first, and without the drive new recordings go there.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

from ..platform_bridge import record_drive

ON_DRIVE = "premium-datasets"  # beside the Teach tab's own "datasets/<game>"
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")  # same as dataset.safe_id


def default_root(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "datasets"


def write_root(data_root: Path) -> Path:
    """Where a NEW recording is saved."""
    s = record_drive.status(Path(data_root))
    return Path(s["save_to"]) / ON_DRIVE if s["on_drive"] else default_root(data_root)


def read_roots(data_root: Path) -> List[Path]:
    """Every folder with recordings that exists now: the normal one first, then every drive picked so far."""
    drives = record_drive.roots(Path(data_root))[1:]
    return [r for r in [default_root(data_root), *(d / ON_DRIVE for d in drives)] if r.is_dir()]  # fmt: skip


def find(data_root: Path, dataset_id: str) -> Path:
    """The folder of one recording, wherever it is (normal folder first); a new id goes to :func:`write_root`."""
    if not isinstance(dataset_id, str) or not _ID_RE.match(dataset_id) or ".." in dataset_id:  # fmt: skip
        return default_root(data_root) / str(dataset_id)  # the caller's own id check refuses it as before  # fmt: skip
    for root in read_roots(data_root):
        if (root / dataset_id).is_dir():
            return root / dataset_id
    return write_root(data_root) / dataset_id


def root_of(data_root: Path, dataset_id: str) -> Path:
    """The recordings folder that holds (or will hold) ``dataset_id``."""
    return find(data_root, dataset_id).parent
