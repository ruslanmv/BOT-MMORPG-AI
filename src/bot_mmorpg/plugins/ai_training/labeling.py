"""Collect frames from a real game and label a held-out test set by hand.

This is what makes AI-teacher labels honest outside the simulator: the student
learns from labels a vision model suggests, but is scored only on labels a
person gave.

1. Collect: one frame every few seconds from the capture card chosen in
   Settings (or the screen), shrunk to at most ``MAX_SIDE`` px, saved as an
   AutoTeach dataset (npz, never pickle) in segments of ``SEGMENT_FRAMES``.
   Nothing is labeled yet. Every ``TEST_EVERY``-th segment is reserved for the
   test set; the others are for training.
2. Label: the player labels frames from the reserved test segments only, so
   no frame next to a test frame is ever trained on.
3. Train: ``label_source="teacher"`` on this dataset; the AI labels training
   segments, the gate scores the student on the player's labels.

Capture only: nothing here sends input to a game or reads its memory.
"""

from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from . import dataset as ds

MAX_SIDE = 256
SEGMENT_FRAMES = 30
TEST_EVERY = 5
LABEL_TARGET = 50
MIN_HUMAN_LABELS = 30
MAX_INTERVAL_S = 30.0
MAX_DURATION_S = 30 * 60

# Starting points the player can edit before collecting.
CLASS_PRESETS: Dict[str, List[str]] = {
    "gta_v": ["on_foot", "driving", "map_open", "menu_or_phone", "cutscene"],
    "gta_vi": ["on_foot", "driving", "map_open", "menu_or_phone", "cutscene"],
    "_default": ["gameplay", "map_open", "menu", "cutscene", "loading"],
}


def presets(game_id: str) -> List[str]:
    return list(CLASS_PRESETS.get(game_id, CLASS_PRESETS["_default"]))


def shrink(rgb: np.ndarray, max_side: int = MAX_SIDE) -> np.ndarray:
    """Area-average downscale by an integer factor (numpy only), uint8 RGB."""
    rgb = np.asarray(rgb)
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ds.DatasetError("frames must be RGB (H, W, 3)")
    f = max(1, int(np.ceil(max(rgb.shape[:2]) / max_side)))
    if f == 1:
        return rgb.astype(np.uint8)
    h, w = (rgb.shape[0] // f) * f, (rgb.shape[1] // f) * f
    small = rgb[:h, :w].reshape(h // f, f, w // f, f, 3).mean(axis=(1, 3))
    return small.round().astype(np.uint8)


def _clean_classes(classes: List[str]) -> List[str]:
    out = []
    for c in classes:
        c = "_".join(str(c).strip().lower().split())[:40]
        if c and c not in out:
            out.append(c)
    if not 2 <= len(out) <= 12:
        raise ds.DatasetError("choose between 2 and 12 labels")
    return out


MAX_EMPTY_READS = 15  # ~30 s at the default interval


class Collector:
    """Background frame collection into a new labeling dataset (one at a time)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.state: Dict[str, Any] = {"running": False}

    def start(
        self,
        root: Path,
        dataset_id: str,
        classes: List[str],
        game_id: str,
        platform_id: str,
        source_factory: Callable[[], Any],
        source_label: str,
        every_s: float = 2.0,
        duration_s: float = 300.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> Dict[str, Any]:
        with self._lock:
            if self.state.get("running"):
                raise ds.DatasetError("a collection is already running")
            every_s = float(min(max(every_s, 0.5), MAX_INTERVAL_S))
            duration_s = float(min(max(duration_s, every_s), MAX_DURATION_S))
            classes = _clean_classes(classes)
            writer = ds.DatasetWriter(
                Path(root),
                dataset_id,
                purpose="Frames collected for labeling (visual learning)",
                game_id=game_id,
                platform_id=platform_id,
                label_classes=classes,
                source=source_label,
            )
            if writer.episode_ids:
                raise ds.DatasetError("that dataset already exists; pick a new name")
            writer.manifest["labeling"] = {
                "version": 1,
                "test_every": TEST_EVERY,
                "segment_frames": SEGMENT_FRAMES,
                "every_s": every_s,
                "target": LABEL_TARGET,
                "min_human_labels": MIN_HUMAN_LABELS,
            }
            writer.save()
            self._stop.clear()
            self.state = {
                "running": True,
                "dataset_id": writer.dataset_id,
                "frames": 0,
                "segments": 0,
                "planned_frames": int(duration_s // every_s),
                "error": None,
            }
            self._thread = threading.Thread(
                target=self._run,
                args=(writer, source_factory, every_s, duration_s, sleep),
                daemon=True,
                name="label-collect",
            )
            self._thread.start()
            return dict(self.state)

    def _run(self, writer, source_factory, every_s, duration_s, sleep) -> None:
        frames: List[np.ndarray] = []
        seg = 0

        def flush() -> None:
            nonlocal frames, seg
            if not frames:
                return
            role = "test" if seg % TEST_EVERY == TEST_EVERY - 1 else "train"
            n = len(frames)
            writer.add_episode(
                f"seg-{seg:04d}",
                np.stack(frames),
                np.zeros(n, np.int64),
                provenance="captured_frames",
                label_mask=np.zeros(n, bool),
                meta={"role": role, "human_labels": 0},
            )
            seg += 1
            frames = []
            with self._lock:
                self.state["segments"] = seg

        try:
            src = source_factory()
            with src:
                deadline = time.monotonic() + duration_s
                empty = 0
                planned = max(1, int(duration_s // every_s))
                while not self._stop.is_set() and time.monotonic() < deadline:
                    f = src.read()
                    if f is None:
                        empty += 1
                        if empty >= MAX_EMPTY_READS:
                            raise RuntimeError(
                                "the capture source stopped sending pictures; "
                                "check the cable and that no other app holds the card "
                                "(frames collected so far are kept)"
                            )
                    else:
                        empty = 0
                        frames.append(shrink(f.image))
                        with self._lock:
                            self.state["frames"] += 1
                        if len(frames) >= SEGMENT_FRAMES:
                            flush()
                        if self.state["frames"] >= planned:
                            break
                    sleep(every_s)
            flush()
        except Exception as e:  # noqa: BLE001 -- shown to the player
            with self._lock:
                self.state["error"] = str(e)
            try:
                flush()
            except Exception:  # noqa: BLE001,S110 -- keep what was saved
                pass
        finally:
            with self._lock:
                self.state["running"] = False

    def stop(self) -> Dict[str, Any]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(10)
        return self.status()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state)


# ---- labeling ---------------------------------------------------------------
def _labeling_manifest(root: Path, dataset_id: str) -> Dict[str, Any]:
    m = ds.load_manifest(Path(root), dataset_id)
    if "labeling" not in m:
        raise ds.DatasetError("this dataset was not collected for labeling")
    return m


def _order(dataset_id: str, episode_id: str, i: int) -> str:
    return hashlib.sha256(f"{dataset_id}:{episode_id}:{i}".encode()).hexdigest()


def queue(
    root: Path, dataset_id: str, limit: int = LABEL_TARGET
) -> List[Tuple[str, int]]:
    """Unlabeled frames from the reserved test segments, spread across segments
    in a stable order, up to ``limit`` minus what is already labeled."""
    m = _labeling_manifest(root, dataset_id)
    tests = [e for e in m["episodes"] if (e.get("meta") or {}).get("role") == "test"]
    done = sum((e.get("meta") or {}).get("human_labels", 0) for e in tests)
    want = max(0, limit - done)
    per: List[List[Tuple[str, int]]] = []
    for e in tests:
        _, _, mask = ds.load_episode(Path(root), dataset_id, e)
        todo = [(e["episode_id"], i) for i in range(len(mask)) if not mask[i]]
        todo.sort(key=lambda t: _order(dataset_id, *t))
        per.append(todo)
    out: List[Tuple[str, int]] = []
    while len(out) < want and any(per):  # round-robin across test segments
        for lst in per:
            if lst and len(out) < want:
                out.append(lst.pop(0))
    return out


def _entry(m: Dict[str, Any], episode_id: str) -> Dict[str, Any]:
    for e in m["episodes"]:
        if e["episode_id"] == episode_id:
            return e
    raise ds.DatasetError(f"unknown episode {episode_id}")


def frame_png(root: Path, dataset_id: str, episode_id: str, index: int) -> bytes:
    from .gateway import png_bytes

    m = _labeling_manifest(root, dataset_id)
    frames, _, _ = ds.load_episode(Path(root), dataset_id, _entry(m, episode_id))
    if not 0 <= index < len(frames):
        raise ds.DatasetError("frame index out of range")
    return png_bytes(frames[index])


def set_label(
    root: Path, dataset_id: str, episode_id: str, index: int, label: Optional[str]
) -> Dict[str, Any]:
    """Save (or clear, with ``label=None``) a person's label on a test frame."""
    root = Path(root)
    m = _labeling_manifest(root, dataset_id)
    entry = _entry(m, episode_id)
    if (entry.get("meta") or {}).get("role") != "test":
        raise ds.DatasetError(
            "only frames from the reserved test segments are labeled by hand"
        )
    classes = m["label_schema"]["classes"]
    frames, labels, mask = ds.load_episode(root, dataset_id, entry)
    if not 0 <= index < len(frames):
        raise ds.DatasetError("frame index out of range")
    if label is None:
        mask[index] = False
        labels[index] = 0
    else:
        if label not in classes:
            raise ds.DatasetError(f"unknown label {label!r}")
        mask[index] = True
        labels[index] = classes.index(label)
    path = ds.contained(
        root, ds.safe_id(dataset_id, "dataset_id"), *entry["file"].split("/")
    )
    tmp = path.with_name(path.stem + ".tmp.npz")
    np.savez_compressed(
        tmp, frames=frames, labels=labels.astype(np.int64), label_mask=mask
    )
    tmp.replace(path)
    entry["sha256"] = ds._sha256(path)
    entry["provenance"] = "human_reviewed" if mask.any() else "captured_frames"
    entry.setdefault("meta", {})["human_labels"] = int(mask.sum())
    _save_manifest(root, dataset_id, m)
    return progress(root, dataset_id)


def _save_manifest(root: Path, dataset_id: str, m: Dict[str, Any]) -> None:
    import json
    import os

    mpath = ds.contained(
        Path(root), ds.safe_id(dataset_id, "dataset_id"), "manifest.json"
    )
    tmp = mpath.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, mpath)


def progress(root: Path, dataset_id: str) -> Dict[str, Any]:
    m = _labeling_manifest(root, dataset_id)
    tests = [e for e in m["episodes"] if (e.get("meta") or {}).get("role") == "test"]
    trains = [e for e in m["episodes"] if (e.get("meta") or {}).get("role") == "train"]
    counts = {c: 0 for c in m["label_schema"]["classes"]}
    labeled = 0
    for e in tests:
        _, labels, mask = ds.load_episode(Path(root), dataset_id, e)
        labeled += int(mask.sum())
        for v in labels[mask]:
            counts[m["label_schema"]["classes"][int(v)]] += 1
    return {
        "dataset_id": m["dataset_id"],
        "game_id": m.get("game_id"),
        "classes": m["label_schema"]["classes"],
        "human_labeled": labeled,
        "per_class": counts,
        "target": m["labeling"]["target"],
        "min_needed": m["labeling"]["min_human_labels"],
        "test_frames": sum(e["frames"] for e in tests),
        "train_frames": sum(e["frames"] for e in trains),
        "ready_for_training": labeled >= m["labeling"]["min_human_labels"]
        and sum(1 for v in counts.values() if v) >= 2
        and bool(trains),
    }


def list_labeling_datasets(root: Path) -> List[Dict[str, Any]]:
    out = []
    base = Path(root)
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir()):
        if (d / "manifest.json").is_file():
            try:
                out.append(progress(base, d.name))
            except ds.DatasetError:
                continue
    return out
