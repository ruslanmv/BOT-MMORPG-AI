"""Find the round minimap, let a person confirm it, and cut it out before anything is made smaller."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np

CROP = 192  # every minimap crop is brought to this size
RING = 90  # ... and the ring to this radius
SMALLEST = 34  # a ring smaller than this in the picture has too little detail


class NotUsable(ValueError):
    """The picture cannot be calibrated, with the reason in plain words."""


@dataclass
class Calibration:
    layout: str
    frame: tuple  # width, height of the full picture
    circle: tuple  # x, y, radius in the full picture
    ring: float  # brightness of the ring
    turning: bool = False  # the map turns with the camera
    confirmed: bool = False
    status: dict = field(
        default_factory=dict
    )  # name -> [x0, y0, x1, y1] as shares of the picture
    version: int = 1

    def check(self, full) -> None:
        h, w = full.shape[:2]
        if (w, h) != tuple(self.frame):
            raise NotUsable(
                f"calibrated for {self.frame[0]}x{self.frame[1]}, the picture is {w}x{h}: calibrate again"
            )
        if not self.confirmed:
            raise NotUsable("nobody has confirmed the minimap crop yet")

    def crop(self, full):
        """The minimap at full detail, then scaled to one common size."""
        self.check(full)
        x, y, r = self.circle
        k = RING / r
        m = np.array([[k, 0, CROP / 2 - k * x], [0, k, CROP / 2 - k * y]], np.float32)
        return cv2.warpAffine(full, m, (CROP, CROP), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REPLICATE)  # fmt: skip

    def boxes(self, full) -> dict:
        h, w = full.shape[:2]
        return {
            n: full[
                int(b[1] * h) : max(int(b[3] * h), int(b[1] * h) + 1),
                int(b[0] * w) : int(b[2] * w),
            ]
            for n, b in self.status.items()
        }

    def overlay(self, full):
        """The picture with the crops drawn on it: this is what the player confirms."""
        im = full.copy()
        x, y, r = (int(round(v)) for v in self.circle)
        cv2.circle(im, (x, y), r, (0, 0, 255), 2)
        h, w = im.shape[:2]
        for n, b in self.status.items():
            p = (int(b[0] * w), int(b[1] * h))
            cv2.rectangle(im, p, (int(b[2] * w), int(b[3] * h)), (0, 200, 255), 2)
            cv2.putText(im, n, (p[0], p[1] - 6), 0, 0.6, (0, 200, 255), 2)
        return im

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=1))

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text())
        return cls(**{**d, "frame": tuple(d["frame"]), "circle": tuple(d["circle"])})


def find_circle(full, corner="upper_left"):
    """The most ring-like circle in one corner (a quarter of the width, half of the height)."""
    h, w = full.shape[:2]
    y1, x1 = h // 2, int(w * 0.3)
    x0 = 0 if "left" in corner else w - x1
    part = cv2.cvtColor(full[:y1, x0 : x0 + x1], cv2.COLOR_BGR2GRAY)
    small, big = max(8, int(h * 0.05)), int(h * 0.2)
    found = cv2.HoughCircles(cv2.GaussianBlur(part, (3, 3), 0), cv2.HOUGH_GRADIENT, 1, small, param1=140, param2=22,
                             minRadius=small, maxRadius=big)  # fmt: skip
    if found is None:
        raise NotUsable("no round minimap found in this corner")
    best = None
    for x, y, r in found[0][:12]:
        for rr in np.arange(r - 4, r + 4.5, 0.5):  # the ring itself, not its edge
            v = _ring(part, x, y, rr)
            if v is None:
                continue
            score = float(v.mean() - 1.5 * v.std())
            if best is None or score > best[0]:
                best = (score, float(x), float(y), float(rr), float(v.mean()))
    if best is None or best[0] < 90:
        raise NotUsable("no clear ring around the minimap")
    _, x, y, r, bright = best
    if r < SMALLEST:
        raise NotUsable(
            f"the minimap is only {2 * r:.0f} pixels wide here: record the full-size picture"
        )
    return (x + x0, y, r), bright


def _ring(gray, x, y, r, n=72):
    a = np.linspace(0, math.tau, n, endpoint=False)
    px, py = np.round(x + r * np.cos(a)).astype(int), np.round(y + r * np.sin(a)).astype(int)  # fmt: skip
    if px.min() < 0 or py.min() < 0 or px.max() >= gray.shape[1] or py.max() >= gray.shape[0]:  # fmt: skip
        return None
    return gray[py, px].astype(float)


def calibrate(full, *, layout="game", status=None, corner="upper_left") -> Calibration:
    circle, bright = find_circle(full, corner)
    return Calibration(layout, (full.shape[1], full.shape[0]), circle, bright, status=status or {})  # fmt: skip


def readable(crop, ring=238.0) -> bool:
    """Is the minimap there? Its ring must look as it did at the calibration."""
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    best = max((_ring(g, CROP / 2, CROP / 2, r) for r in (RING - 1, RING, RING + 1)), key=np.mean)  # fmt: skip
    return abs(np.median(best) - ring) < 30 and np.mean(np.abs(best - ring) < 45) > 0.8
