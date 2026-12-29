"""Saved observations: one folder per recording, five-second blocks, crops only (no full pictures).

``manifest.json``   version, picture rate, layout, session
``block_0000.npz``  t, valid, segment, reason, and the two crops as JPEG bytes (loaded with ``allow_pickle=False``)
``events.json``     what the mapper may hear when the replay reaches it: goal, fight start/end, marks, survey level
``answers.json``    the truth. Only ``score.py`` opens it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

import cv2
import numpy as np

VERSION = 1
BLOCK_S = 5.0
GAP_S = 1.0  # a longer hole between two pictures is a real gap: a new segment
REASONS = ("ok", "menu", "loading", "not in front", "stale", "no picture")


@dataclass
class Frame:
    """One moment. ``map`` and ``scene`` are None while the picture may not be used (menu, loading, ...)."""

    t: float
    map: Optional[np.ndarray]
    scene: Optional[np.ndarray]
    segment: int = 0
    reason: str = "ok"


class FrameGate:
    """Decides which pictures may be used. The same picture again and again is an old picture, not a quiet game."""

    def __init__(self, stale_after_s=0.6):
        self.stale_after_s, self._last, self._since = stale_after_s, None, None
        self.segment, self._t, self._broken = 0, None, False

    def check(self, t: float, full, reason="ok") -> Frame:
        if self._t is not None and t - self._t > GAP_S:
            self._broken = True
        self._t = t
        if full is None and reason == "ok":
            reason = "no picture"
        if reason == "ok":
            small = full[::7, ::7].tobytes()
            if small == self._last:
                if t - self._since >= self.stale_after_s:
                    reason = "stale"
            else:
                self._last, self._since = small, t
        else:
            self._last = self._since = None  # nothing from before a menu is used again
        if reason in ("loading", "not in front", "menu"):
            self._broken = True
        if reason == "ok" and self._broken:
            self.segment, self._broken = self.segment + 1, False
        return Frame(t, None, None, self.segment, reason)


def _pack(images):
    blobs = [
        b""
        if im is None
        else cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 93])[1].tobytes()
        for im in images
    ]
    ends = np.cumsum([len(b) for b in blobs]).astype(np.int64)
    return np.frombuffer(b"".join(blobs), np.uint8), ends


def _unpack(blob, ends):
    start = 0
    for end in ends:
        yield (
            None if end == start else cv2.imdecode(blob[start:end], cv2.IMREAD_COLOR)
        )
        start = end


def save(
    folder, frames, *, events, answers=None, layout="", session="", source=""
) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    blocks, n, t0, last = [], 0, None, None
    for f in frames:
        t0 = f.t if t0 is None else t0
        k = int((f.t - t0) / BLOCK_S)
        while len(blocks) <= k:
            blocks.append([])
        blocks[k].append(f)
        n, last = n + 1, f.t
    for k, block in enumerate(blocks):
        maps, map_ends = _pack([f.map for f in block])
        scenes, scene_ends = _pack([f.scene for f in block])
        np.savez(
            folder / f"block_{k:04d}.npz",
            t=np.array([f.t for f in block], np.float64),
            segment=np.array([f.segment for f in block], np.int32),
            reason=np.array([REASONS.index(f.reason) for f in block], np.int8),
            map=maps, map_ends=map_ends, scene=scenes, scene_ends=scene_ends,
        )  # fmt: skip
    manifest = {"version": VERSION, "layout": layout, "session": session, "source": source,
                "blocks": len(blocks), "pictures": n, "seconds": round((last or 0) - (t0 or 0), 2)}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1))
    (folder / "events.json").write_text(json.dumps(events, indent=1))
    if answers is not None:
        (folder / "answers.json").write_text(json.dumps(answers, indent=1))
    return manifest


def frames(folder) -> Iterator[Frame]:
    """Every picture in order. The state of the reader goes on across blocks."""
    folder = Path(folder)
    m = json.loads((folder / "manifest.json").read_text())
    if m["version"] != VERSION:
        raise ValueError(
            f"recording version {m['version']}, this tool reads version {VERSION}"
        )
    for k in range(m["blocks"]):
        with np.load(folder / f"block_{k:04d}.npz", allow_pickle=False) as z:
            for t, seg, why, mp, sc in zip(
                z["t"], z["segment"], z["reason"],
                _unpack(z["map"], z["map_ends"]), _unpack(z["scene"], z["scene_ends"]),
            ):  # fmt: skip
                yield Frame(float(t), mp, sc, int(seg), REASONS[int(why)])


def events(folder) -> dict:
    return json.loads((Path(folder) / "events.json").read_text())
