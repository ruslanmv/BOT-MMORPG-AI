"""The walk labels the pictures: every look of the explorer becomes "this way was open / blocked / climb / water".

Nobody marks anything by hand. The explorer knows which key it held, and a moment later the minimap says what came of it.

    tries = Tries(out / "tries", area="mondstadt")            # a private folder under .dev-data, or nothing is written
    tries.look(now, full, keys, cam, pos, stuck=..., wall=..., walking=..., water=...)   # once per look
    tries.drop()                                              # a fight, a menu, lost: what came of it says nothing
    tries.close()                                             # counts

Rules
- Only ways the picture shows: straight ahead and 45 degrees to either side. Walking back or sideways teaches nothing.
- Only what was really tried. Too short, turned away, slid along something: no label. "Not tried" is not "blocked".
- open: walked OPEN_PX that way. blocked: the explorer says stuck AND it stood still on the last looks with
  the same keys ("stuck" alone is wrong now and then when the minimap position shakes). climb: no plain walking on two looks in a row.
  water: the minimap shows water close by that way (the explorer never walks in to find out).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

LABELS = ("open", "blocked", "climb", "water")
AHEAD = {"w": 0, "w+d": 45, "w+a": -45}  # from the way the camera looks
OPEN_PX = 3.5  # minimap pixels: about 1.8 s of walking
WAIT_S = (
    4.2  # up to 1.7 s to the obstacle, 1.5 s until "stuck" is sure, and a little room
)
EVERY_S = 0.8  # neighbouring pictures teach nothing new
STOOD_PX = (
    0.6  # between the last two looks and the two before (0.7 s; a free walk moves 1.4)
)
TURNED = 25  # degrees the camera may turn before the picture shows another way
WATER = 0.2  # as the explorer's guard
SIZE = (448, 256)
BLOCK = 96  # map pixels: pictures of one block never go to both training and test


class Tries:
    def __init__(self, out, area: str = "map"):
        self.out, self.area = Path(out).resolve(), area
        if ".dev-data" not in self.out.parts:
            raise ValueError("game pictures are private: the folder must be under .dev-data")  # fmt: skip
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = self.out / "tries.jsonl"
        self.n = len(list(self.out.glob("*.jpg")))
        self.waiting, self.keys, self.last, self.bad = [], None, -1e9, 0
        self.path = []  # the last places since these keys were pressed
        self.counts = dict.fromkeys(LABELS, 0) | {"no label": 0}

    def look(self, now, full, keys, cam, pos, stuck=False, wall=False, walking=True, water=0.0) -> None:  # fmt: skip
        """``keys``: held since the last look, None when standing. ``cam``: the corrected camera reading. ``pos``: map pixels."""
        pos = np.asarray(pos, float)
        self.bad = 0 if walking else self.bad + 1
        if keys != self.keys and walking:
            self.drop()
            self.path = []
        self.path = (self.path + [pos])[-4:]
        if self.bad >= 2:
            self._all("climb", now)
        elif self.bad:
            return  # one flash says nothing: wait for the next look
        elif stuck or wall:
            self._all("blocked" if self._stood() else None, now)
        self.keys = keys
        for w in list(self.waiting):
            way = math.radians(w["cam"] + w["rel"])
            d = pos - w["pos"]
            along = d[0] * math.sin(way) - d[1] * math.cos(way)
            aside = abs(d[0] * math.cos(way) + d[1] * math.sin(way))
            if along >= OPEN_PX:
                self._done(w, "open" if aside <= 0.6 * along else None, now)
            elif now - w["t"] > WAIT_S or abs((cam - w["cam"] + 180) % 360 - 180) > TURNED:  # fmt: skip
                self._done(w, None, now)
        if keys not in AHEAD or self.bad or stuck or wall or now - self.last < EVERY_S:
            return
        self.last = now
        ok, jpg = cv2.imencode(".jpg", cv2.resize(full, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])  # fmt: skip
        w = {"t": now, "cam": cam, "rel": AHEAD[keys], "pos": pos, "jpg": jpg}
        self.waiting.append(w)
        if water > WATER:
            self._done(w, "water", now)

    def drop(self) -> None:
        for w in list(self.waiting):
            self._done(w, None, w["t"])

    def close(self) -> dict:
        self.drop()
        return dict(self.counts)

    def _stood(self) -> bool:
        """Four looks with the same keys, and the last two are where the two before were. The explorer says "stuck" while the
        window still holds some walking, and turns at once: then its "wall" is never true (0 of 25 in Luanti, 2026-12-27)."""
        if len(self.path) < 4:
            return False
        a, b = np.mean(self.path[:2], 0), np.mean(self.path[2:], 0)
        return float(np.linalg.norm(b - a)) < STOOD_PX

    def _all(self, label, now) -> None:
        for w in list(self.waiting):
            self._done(w, label if now - w["t"] <= WAIT_S else None, now)

    def _done(self, w, label, now) -> None:
        self.waiting.remove(w)
        self.counts[label or "no label"] += 1
        if label is None:
            return
        name = f"{self.n:06d}.jpg"
        self.n += 1
        (self.out / name).write_bytes(w["jpg"].tobytes())
        x, y = (int(v // BLOCK) for v in w["pos"])
        row = {"file": name, "label": label, "rel": w["rel"], "t": round(w["t"], 2), "after_s": round(now - w["t"], 2),
               "at": [round(float(v), 1) for v in w["pos"]], "place": f"{self.area}:{x},{y}"}  # fmt: skip
        with self.log.open("a") as f:
            f.write(json.dumps(row) + "\n")
