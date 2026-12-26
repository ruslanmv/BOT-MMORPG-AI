"""Safe episode datasets, inspector and leakage-free episode splits.

Fixes two issues found in the M0 audit of the legacy trainer
(src/bot_mmorpg/scripts/train_model.py):

1. Legacy ``.npy`` files are loaded with ``allow_pickle=True`` (via
   ``secure_loader.load_training_data_secure(..., allow_untrusted=True)``),
   so a crafted file can execute code *before* structure validation runs.
   This module stores plain numeric arrays in ``.npz`` shards and always
   loads them with ``allow_pickle=False``.
2. The legacy trainer applies ``random_split`` to temporal windows drawn
   from all files concatenated, so adjacent (near-identical) frames land in
   both train and validation, and windows can span two recordings. Here,
   whole *episodes* are assigned to train/val/test before any sample is
   built, and samples never cross an episode boundary.

The legacy trainer itself is unchanged, so existing Teach/Train workflows
behave exactly as before.

Layout::

    <root>/<dataset_id>/manifest.json
    <root>/<dataset_id>/episodes/<episode_id>.npz   # frames, labels, label_mask
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import numpy as np

SCHEMA_VERSION = 1
MAX_SHARD_BYTES = 512 * 1024 * 1024
MAX_FRAME_SIDE = 1024
MAX_FRAMES_PER_EPISODE = 20_000
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")

PROVENANCE = (
    "human_recorded",  # genuine telemetry from a verified interface
    "human_reviewed",  # labels reviewed by a person
    "teacher_simulator",  # actions the teacher actually applied in the simulator
    "simulator_state",  # labels derived from documented simulator state
    "teacher_inferred",  # AI-suggested labels: never ground truth
    "captured_frames",  # picture only (capture card / screen); labeled by a person later
    "synthetic_fixture",
)


class DatasetError(ValueError):
    pass


def safe_id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or not _ID_RE.match(value) or ".." in value:
        raise DatasetError(f"invalid {what}: {value!r}")
    return value


def contained(root: Path, *parts: str) -> Path:
    """Join under ``root`` and refuse anything that escapes it or is a symlink."""
    root_r = Path(root).resolve()
    p = root_r.joinpath(*parts)
    for anc in [p, *p.parents]:
        if anc == root_r:
            break
        if anc.is_symlink():
            raise DatasetError(f"symlinks are not allowed: {anc}")
    p_r = p.resolve()
    if p_r != root_r and root_r not in p_r.parents:
        raise DatasetError(f"path escapes dataset root: {p}")
    return p_r


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


class DatasetWriter:
    def __init__(
        self,
        root: Path,
        dataset_id: str,
        *,
        purpose: str,
        game_id: str,
        platform_id: str,
        label_classes: Sequence[str],
        source: str,
    ) -> None:
        self.root = Path(root)
        self.dataset_id = safe_id(dataset_id, "dataset_id")
        self.dir = contained(self.root, self.dataset_id)
        (self.dir / "episodes").mkdir(parents=True, exist_ok=True)
        self.manifest: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "dataset_id": self.dataset_id,
            "purpose": purpose,
            "source": source,
            "game_id": game_id,
            "platform_id": platform_id,
            "label_schema": {"type": "single_label", "classes": list(label_classes)},
            "created_at": time.time(),
            "episodes": [],
        }
        mpath = self.dir / "manifest.json"
        if mpath.exists():
            existing = json.loads(mpath.read_text(encoding="utf-8"))
            if existing.get("label_schema") != self.manifest["label_schema"]:
                raise DatasetError("label schema differs from existing dataset")
            self.manifest = existing

    @property
    def episode_ids(self) -> list[str]:
        return [e["episode_id"] for e in self.manifest["episodes"]]

    def add_episode(
        self,
        episode_id: str,
        frames: np.ndarray,
        labels: np.ndarray,
        *,
        provenance: str,
        label_mask: np.ndarray | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        safe_id(episode_id, "episode_id")
        if episode_id in self.episode_ids:
            raise DatasetError(f"duplicate episode_id {episode_id}")
        if provenance not in PROVENANCE:
            raise DatasetError(f"unknown provenance {provenance!r}")
        frames = np.asarray(frames)
        labels = np.asarray(labels)
        n = len(frames)
        _check_frames(frames)
        if labels.shape != (n,) or labels.dtype.kind not in "iu":
            raise DatasetError("labels must be an int array with one label per frame")
        n_cls = len(self.manifest["label_schema"]["classes"])
        if label_mask is None:
            label_mask = np.ones(n, dtype=bool)
        label_mask = np.asarray(label_mask, dtype=bool)
        if label_mask.shape != (n,):
            raise DatasetError("label_mask shape mismatch")
        if np.any((labels[label_mask] < 0) | (labels[label_mask] >= n_cls)):
            raise DatasetError("label out of range for label schema")
        rel = f"episodes/{episode_id}.npz"
        path = contained(self.dir, "episodes", f"{episode_id}.npz")
        np.savez_compressed(
            path,
            frames=frames.astype(np.uint8),
            labels=labels.astype(np.int64),
            label_mask=label_mask,
        )
        entry = {
            "episode_id": episode_id,
            "file": rel,
            "sha256": _sha256(path),
            "frames": int(n),
            "provenance": provenance,
            "meta": meta or {},
        }
        self.manifest["episodes"].append(entry)
        self.save()
        return entry

    def save(self) -> Path:
        mpath = self.dir / "manifest.json"
        tmp = mpath.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self.manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        os.replace(tmp, mpath)
        return mpath


def _check_frames(frames: np.ndarray) -> None:
    if frames.ndim != 4 or frames.shape[3] != 3:
        raise DatasetError(f"frames must be (N,H,W,3), got {frames.shape}")
    if frames.dtype != np.uint8:
        raise DatasetError("frames must be uint8")
    if not (1 <= len(frames) <= MAX_FRAMES_PER_EPISODE):
        raise DatasetError("episode frame count out of bounds")
    if max(frames.shape[1], frames.shape[2]) > MAX_FRAME_SIDE:
        raise DatasetError("frame dimensions exceed limit")


# ---------------------------------------------------------------------------
# Reading / inspection
# ---------------------------------------------------------------------------


def load_manifest(root: Path, dataset_id: str) -> dict[str, Any]:
    d = contained(Path(root), safe_id(dataset_id, "dataset_id"))
    mpath = d / "manifest.json"
    if not mpath.is_file():
        raise DatasetError(f"dataset {dataset_id} has no manifest")
    if mpath.stat().st_size > 16 * 1024 * 1024:
        raise DatasetError("manifest too large")
    m = json.loads(mpath.read_text(encoding="utf-8"))
    if m.get("schema_version") != SCHEMA_VERSION:
        raise DatasetError("unsupported dataset schema version")
    return m


def load_episode(
    root: Path, dataset_id: str, entry: dict[str, Any], verify_hash: bool = True
):
    d = contained(Path(root), safe_id(dataset_id, "dataset_id"))
    rel = str(entry.get("file", ""))
    if not rel.startswith("episodes/") or not rel.endswith(".npz"):
        raise DatasetError(f"bad episode file reference {rel!r}")
    path = contained(d, *rel.split("/"))
    if not path.is_file():
        raise DatasetError(f"missing episode file {rel}")
    if path.stat().st_size > MAX_SHARD_BYTES:
        raise DatasetError(f"episode file too large: {rel}")
    if verify_hash and _sha256(path) != entry.get("sha256"):
        raise DatasetError(f"hash mismatch for {rel}")
    with np.load(path, allow_pickle=False) as z:  # never unpickle
        if set(z.files) != {"frames", "labels", "label_mask"}:
            raise DatasetError(f"unexpected arrays in {rel}: {z.files}")
        frames, labels, mask = z["frames"], z["labels"], z["label_mask"]
    _check_frames(frames)
    if labels.shape != (len(frames),) or mask.shape != (len(frames),):
        raise DatasetError(f"label/frame count mismatch in {rel}")
    return frames, labels, mask


def inspect_dataset(root: Path, dataset_id: str) -> dict[str, Any]:
    """Quality report. Corrupt items are counted with reasons, never dropped silently."""
    report: dict[str, Any] = {
        "dataset_id": dataset_id,
        "ok": False,
        "episodes": 0,
        "frames": 0,
        "labeled_frames": 0,
        "missing_labels": 0,
        "duplicate_frames": 0,
        "class_counts": {},
        "provenance": {},
        "frame_shape": None,
        "rejected": [],
        "issues": [],
    }
    try:
        m = load_manifest(root, dataset_id)
    except (DatasetError, json.JSONDecodeError) as e:
        report["issues"].append(str(e))
        return report
    classes = m["label_schema"]["classes"]
    counts = np.zeros(len(classes), dtype=np.int64)
    seen: set = set()
    shapes: set = set()
    for entry in m.get("episodes", []):
        try:
            frames, labels, mask = load_episode(root, dataset_id, entry)
        except (DatasetError, ValueError, OSError) as e:
            report["rejected"].append(
                {"episode_id": entry.get("episode_id"), "reason": str(e)}
            )
            continue
        report["episodes"] += 1
        report["frames"] += len(frames)
        report["labeled_frames"] += int(mask.sum())
        report["missing_labels"] += int((~mask).sum())
        prov = entry.get("provenance", "unknown")
        report["provenance"][prov] = report["provenance"].get(prov, 0) + len(frames)
        shapes.add(tuple(frames.shape[1:]))
        lab = labels[mask]
        lab = lab[(lab >= 0) & (lab < len(classes))]
        counts += np.bincount(lab, minlength=len(classes))
        for f in frames:
            h = hashlib.blake2b(f.tobytes(), digest_size=12).digest()
            if h in seen:
                report["duplicate_frames"] += 1
            seen.add(h)
    report["class_counts"] = {c: int(n) for c, n in zip(classes, counts)}
    if len(shapes) == 1:
        report["frame_shape"] = list(next(iter(shapes)))
    elif len(shapes) > 1:
        report["issues"].append(f"inconsistent frame shapes: {sorted(shapes)}")
    if report["rejected"]:
        report["issues"].append(f"{len(report['rejected'])} episode(s) rejected")
    if report["episodes"] < 3:
        report["issues"].append(
            "need at least 3 episodes for independent train/val/test"
        )
    nz = counts[counts > 0]
    if len(nz) and nz.max() / max(nz.min(), 1) > 20:
        report["issues"].append("severe class imbalance (>20x)")
    if report["labeled_frames"] == 0:
        report["issues"].append("no labeled frames")
    report["ok"] = not report["issues"]
    return report


# ---------------------------------------------------------------------------
# Splits
# ---------------------------------------------------------------------------


def _unit(seed: int, episode_id: str) -> float:
    h = hashlib.sha256(f"{seed}:{episode_id}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def split_episodes(
    episode_ids: Iterable[str], fractions: dict[str, float], seed: int
) -> dict[str, list[str]]:
    """Deterministic episode-level split. Same ids+seed -> same split.

    Each episode's split depends only on ``hash(seed, episode_id)``, so adding
    episodes later (improvement rounds) never moves an existing episode into
    another split: an episode trained on in round 0 cannot become a test
    episode in round 2. Only when a split would be empty (tiny datasets) does
    it fall back to rank-based assignment so every split has >= 1 episode.
    """
    ids = sorted(set(episode_ids))
    n = len(ids)
    if n < 3:
        raise DatasetError("need at least 3 episodes to split independently")
    t_train = fractions["train"]
    t_val = t_train + fractions["val"]
    out: dict[str, list[str]] = {"train": [], "val": [], "test": []}
    for i in ids:
        u = _unit(seed, i)
        out["train" if u < t_train else "val" if u < t_val else "test"].append(i)
    if all(out.values()):
        return out
    order = sorted(ids, key=lambda i: _unit(seed, i))
    n_test = max(1, round(n * fractions["test"]))
    n_val = max(1, round(n * fractions["val"]))
    n_train = n - n_test - n_val
    if n_train < 1:
        raise DatasetError("not enough episodes for the requested split")
    return {
        "train": order[:n_train],
        "val": order[n_train : n_train + n_val],
        "test": order[n_train + n_val :],
    }


def split_id(split: dict[str, list[str]]) -> str:
    blob = json.dumps(split, sort_keys=True).encode()
    return "split_" + hashlib.sha256(blob).hexdigest()[:16]


@dataclass
class ArraysForSplit:
    frames: np.ndarray
    labels: np.ndarray  # int64
    episodes: list[str]


def collect_split(
    root: Path, dataset_id: str, episode_ids: Sequence[str]
) -> ArraysForSplit:
    m = load_manifest(root, dataset_id)
    by_id = {e["episode_id"]: e for e in m["episodes"]}
    frames: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    for eid in episode_ids:
        f, lab, mask = load_episode(root, dataset_id, by_id[eid])
        frames.append(f[mask])  # samples never cross episodes (seq_len == 1)
        labels.append(lab[mask])
    if not frames:
        raise DatasetError("empty split")
    return ArraysForSplit(
        np.concatenate(frames), np.concatenate(labels), list(episode_ids)
    )


def iter_split_batches(
    root: Path, dataset_id: str, episode_ids: Sequence[str], batch_size: int
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Stream masked, independent examples in exactly the order of collect_split.

    Carry a partial batch across shard boundaries so inference batch shapes
    are unchanged. Only for single-frame scoring, never temporal sequences.
    """
    if batch_size < 1:
        raise ValueError("Expected a positive batch size")
    manifest = load_manifest(root, dataset_id)
    entries = {e["episode_id"]: e for e in manifest["episodes"]}
    filled = 0
    shape = None
    for eid in episode_ids:
        frames, labels, mask = load_episode(root, dataset_id, entries[eid])
        if mask.dtype != np.bool_ or labels.dtype.kind not in "iu":
            raise DatasetError("Expected a boolean label mask and integer labels")
        if shape is None:
            shape = frames.shape[1:]
        elif frames.shape[1:] != shape:
            raise DatasetError("inconsistent frame shapes")
        indices = np.flatnonzero(mask)
        while indices.size:
            if not filled:
                x = np.empty((batch_size, *shape), dtype=np.uint8)
                y = np.empty(batch_size, dtype=np.int64)
            take = min(batch_size - filled, len(indices))
            dest = slice(filled, filled + take)
            x[dest] = frames[indices[:take]]
            y[dest] = labels[indices[:take]]
            indices = indices[take:]
            filled += take
            if filled == batch_size:
                yield x, y
                filled = 0
        # Release the decompressed shard before reading the next one.
        del frames, labels, mask
    if filled:
        yield x[:filled], y[:filled]


def make_torch_dataset(arrays: ArraysForSplit, num_classes: int):
    """Same preprocessing as legacy GameplayDataset: CHW float32 / 255, and a
    one-hot float target for the legacy BCEWithLogits loss."""
    import torch
    from torch.utils.data import TensorDataset

    x = torch.from_numpy(arrays.frames).permute(0, 3, 1, 2).float().div_(255.0)
    y = torch.nn.functional.one_hot(
        torch.from_numpy(arrays.labels).long(), num_classes
    ).float()
    return TensorDataset(x, y)


def compact_dataset(arrays: ArraysForSplit, num_classes: int):
    """Share raw frames with NumPy. Pair with normalized_batch in DataLoader."""
    import torch
    from torch.utils.data import TensorDataset

    frames = torch.from_numpy(arrays.frames).permute(0, 3, 1, 2)
    labels = torch.nn.functional.one_hot(
        torch.from_numpy(arrays.labels).long(), num_classes
    )
    return TensorDataset(frames, labels.float())


def normalized_batch(samples):
    """Stack before normalizing so the source storage is never mutated."""
    from torch.utils.data import default_collate

    frames, labels = default_collate(samples)
    return frames.float().div_(255.0), labels


def dataset_frames_shape(root: Path, dataset_id: str) -> tuple[int, ...]:
    rep = inspect_dataset(root, dataset_id)
    if not rep["frame_shape"]:
        raise DatasetError("dataset has no consistent frame shape")
    return tuple(rep["frame_shape"])
