"""Pictures of chests that label themselves. (No key is pressed here, nothing is decided here.)

The explorer keeps its last looks for a minute. When it stands at a chest (its prompt is on the screen), the place of the chest is known. For every
look before, the place and the camera are known too: so we know where in that picture the chest was, or that it was out of view.

    looks = Looks(".dev-data/chest_eyes/run1", area="mondstadt-1", fov=90)
    looks.look(now, full, cam, pos)      # every look; cam: corrected camera reading, pos: map pixels
    looks.found("chest", now, pos)       # once, when the prompt of a chest appears
    looks.close()                        # at the end: also keeps some pictures from places where no chest was found

Rows: {file, label: "chest" or "none", x: 0..1 across the picture, err: how unsure x is, away: map pixels, place, t}. "chest" means it is in that way;
a rock or a hill can hide it. "none" means that nobody found one near: weak, a chest may have been missed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

SIZE = (640, 360)  # a chest far away is small: more pixels than for the ways
EVERY_S, KEEP_S = 0.8, 60.0
NEAR_PX, FAR_PX = (
    3.0,
    30.0,
)  # nearer: the camera behind the player spoils the angle; farther: too small
OFF_PX = 1.5  # how wrong the two places can be together
NONE_FAR = 60.0  # "none": at least this far from everything found
BLOCK = 96


def turn(a: float, b: float) -> float:
    """From b to a, -180..180 degrees."""
    return (a - b + 180) % 360 - 180


def way_to(pos, target) -> float:
    """Compass way (0 north, 90 east) on a map whose y goes down."""
    return math.degrees(math.atan2(target[0] - pos[0], pos[1] - target[1])) % 360


def across(way: float, cam: float, fov: float):
    """Where that way is in the picture, 0 (left edge) .. 1; None when it is out of view. ``fov``: the whole width in degrees."""
    rel = turn(way, cam)
    if abs(rel) >= fov / 2:
        return None
    return 0.5 + math.tan(math.radians(rel)) / (2 * math.tan(math.radians(fov / 2)))


def way_of(x: float, cam: float, fov: float) -> float:
    """The other direction: the compass way of something seen at x, for example a chest or the game's own pointer to it."""
    return (cam + math.degrees(math.atan((2 * x - 1) * math.tan(math.radians(fov / 2))))) % 360  # fmt: skip


class Looks:
    def __init__(self, out, area: str, fov: float, none_each: int = 6):
        self.out, self.area, self.fov, self.none_each = Path(out).resolve(), area, fov, none_each  # fmt: skip
        if ".dev-data" not in self.out.parts:
            raise ValueError("game pictures are private: the folder must be under .dev-data")  # fmt: skip
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = self.out / "looks.jsonl"
        self.n = len(list(self.out.glob("*.jpg")))
        self.kept, self.old, self.finds, self.last = [], [], [], -1e9
        self.counts = {"chest": 0, "none": 0}

    def look(self, now: float, full, cam: float, pos) -> None:
        if now - self.last < EVERY_S:
            return
        self.last = now
        ok, jpg = cv2.imencode(".jpg", cv2.resize(full, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])  # fmt: skip
        self.kept.append({"t": now, "jpg": jpg.tobytes(), "cam": float(cam) % 360, "pos": np.asarray(pos, float)})  # fmt: skip
        while self.kept and now - self.kept[0]["t"] > KEEP_S:
            old = self.kept.pop(0)
            # one in eight is kept for "none", so that a long run stays small
            if len(self.old) < 400 and int(old["t"] / EVERY_S) % 8 == 0:
                self.old.append(old)

    def found(self, kind: str, now: float, pos) -> int:
        """Writes the looks that had it in view; returns how many. The same spot twice counts once."""
        pos = np.asarray(pos, float)
        if any(np.linalg.norm(p - pos) < 6 for p in self.finds):
            return 0
        self.finds.append(pos)
        n = 0
        for w in self.kept:
            away = float(np.linalg.norm(pos - w["pos"]))
            if not NEAR_PX <= away <= FAR_PX:
                continue
            x = across(way_to(w["pos"], pos), w["cam"], self.fov)
            if x is None:
                continue
            off = math.degrees(math.asin(min(1.0, OFF_PX / away)))
            self._write(w, kind, x=round(x, 3), err=round(min(0.5, off / self.fov), 3), away=round(away, 1))  # fmt: skip
            n += 1
        self.kept = []
        return n

    def close(self) -> dict:
        far = [w for w in self.old + self.kept if all(np.linalg.norm(p - w["pos"]) > NONE_FAR for p in self.finds)]  # fmt: skip
        want = self.none_each * max(1, len(self.finds))
        for w in far[:: max(1, len(far) // want)][:want]:
            self._write(w, "none")
        self.kept = self.old = []
        return self.counts

    def _write(self, w, label, **more) -> None:
        name = f"{self.n:06d}.jpg"
        (self.out / name).write_bytes(w["jpg"])
        self.n += 1
        self.counts[label] = self.counts.get(label, 0) + 1
        bx, by = (int(v // BLOCK) for v in w["pos"])
        row = {"file": name, "label": label, **more, "t": round(w["t"], 2), "place": f"{self.area}:{bx},{by}"}  # fmt: skip
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
