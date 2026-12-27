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
        self.need_confirmed()

    def need_confirmed(self) -> None:
        """Only the owner, who looked at the overlay, can confirm; no program does it for them."""
        if not self.confirmed:
            raise NotUsable(
                "nobody has confirmed the minimap crop yet: show overlay() to the owner, then "
                "python devtools/outdoor_map/calibrate.py confirm <calibration.json>"
            )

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


def find_disc(full, corner="upper_left"):
    """A minimap without a bright ring (Genshin Impact, 2026-12-27: a faint, see-through border). The circle along which
    the picture changes most from inside to outside, refined around the Hough candidates."""
    h, w = full.shape[:2]
    y1, x1 = h // 2, int(w * 0.3)
    x0 = 0 if "left" in corner else w - x1
    gray = cv2.GaussianBlur(
        cv2.cvtColor(full[:y1, x0 : x0 + x1], cv2.COLOR_BGR2GRAY), (5, 5), 0
    ).astype(np.float32)
    small, big = max(8, int(h * 0.05)), int(h * 0.15)
    found = cv2.HoughCircles(gray.astype(np.uint8), cv2.HOUGH_GRADIENT, 1, small, param1=80, param2=14,
                             minRadius=small, maxRadius=big)  # fmt: skip
    if found is None:
        raise NotUsable("no round minimap found in this corner")

    def edge(x, y, r):
        a, b = _ring(gray, x, y, r - 4), _ring(gray, x, y, r + 4)
        return (
            -1.0
            if a is None or b is None
            else float(np.mean(np.abs(a - b)) - 0.5 * np.std(a - b))
        )

    best = None
    for x, y, r in found[0][:20]:
        for dx in range(-6, 7, 2):
            for dy in range(-6, 7, 2):
                for rr in np.arange(r - 8, r + 8.5, 1):
                    v = edge(x + dx, y + dy, rr)
                    if best is None or v > best[0]:
                        best = (v, x + dx, y + dy, rr)
    v, x, y, r = best
    if v < 6:
        raise NotUsable("no clear edge around the minimap")
    if r < SMALLEST:
        raise NotUsable(
            f"the minimap is only {2 * r:.0f} pixels wide here: record the full-size picture"
        )
    return (float(x + x0), float(y), float(r)), float(np.median(_ring(gray, x, y, r)))


# Where a game's minimap is, as shares of the picture (x and y of the middle, radius / height). Measured by a person on
# one full-size picture; refine() looks nearby for the exact edge, and the player still confirms the result.
HINTS = {
    # 2026-12-27, 1920x1080. Genshin moves and resizes the minimap with the input mode, so each mode is its own layout.
    "genshin_keyboard": (170 / 1920, 123 / 1080, 100 / 1080),
    "genshin_controller": (207 / 1920, 135 / 1080, 86 / 1080),
}


def refine(full, hint, near=0.25):
    """The exact circle close to a hint: the strongest inside-outside edge within a quarter radius of it."""
    h, w = full.shape[:2]
    hx, hy, hr = hint[0] * w, hint[1] * h, hint[2] * h
    gray = cv2.GaussianBlur(cv2.cvtColor(full, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(
        np.float32
    )
    best, step = None, max(1, int(hr / 40))
    for r in np.arange(hr * (1 - near / 2), hr * (1 + near / 2) + 0.5, step):
        for y in np.arange(hy - hr * near, hy + hr * near + 0.5, step):
            for x in np.arange(hx - hr * near, hx + hr * near + 0.5, step):
                a, b = _ring(gray, x, y, r - 4, 96), _ring(gray, x, y, r + 4, 96)
                if a is not None and b is not None:
                    d = a - b
                    v = float(np.mean(np.abs(d)) - 0.5 * np.std(d))
                    if best is None or v > best[0]:
                        best = (v, float(x), float(y), float(r))
    if best is None or best[0] < 4:
        raise NotUsable("no clear edge of the minimap near where it should be")
    if best[3] < SMALLEST:
        raise NotUsable(
            f"the minimap is only {2 * best[3]:.0f} pixels wide here: record the full-size picture"
        )
    return best[1:], float(np.median(_ring(gray, best[1], best[2], best[3])))


def calibrate(
    full, *, layout="game", status=None, corner="upper_left", hint=None
) -> Calibration:
    if hint is not None:
        # A real game: the circle a person measured, used as it is and confirmed by the player. On Genshin Impact
        # (2026-12-27) find_circle, find_disc and refine all missed on 2 of 2 pictures (icons and the see-through border).
        hx, hy, hr = HINTS.get(hint, hint)
        h, w = full.shape[:2]
        circle = (hx * w, hy * h, hr * h)
        bright = float(
            np.median(_ring(cv2.cvtColor(full, cv2.COLOR_BGR2GRAY), *circle))
        )
        return Calibration(layout, (full.shape[1], full.shape[0]), circle, bright, status=status or {})  # fmt: skip
    try:
        circle, bright = find_circle(full, corner)
    except NotUsable as e:
        if "only" in str(e):  # too small stays too small
            raise
        circle, bright = find_disc(full, corner)
    return Calibration(layout, (full.shape[1], full.shape[0]), circle, bright, status=status or {})  # fmt: skip


def readable(crop, ring=238.0) -> bool:
    """Is the minimap there? Its ring must look as it did at the calibration."""
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    best = max((_ring(g, CROP / 2, CROP / 2, r) for r in (RING - 1, RING, RING + 1)), key=np.mean)  # fmt: skip
    return abs(np.median(best) - ring) < 30 and np.mean(np.abs(best - ring) < 45) > 0.8


def main(argv=None) -> int:
    """``confirm <calibration.json>``: the owner looked at the overlay and types yes, in their own window."""
    import sys

    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != "confirm":
        print(main.__doc__)
        return 2
    cal = Calibration.load(argv[1])
    if not sys.stdin.isatty():
        print(
            "Only the owner can confirm: run this in a PowerShell window and type yes."
        )
        return 1
    print(
        f"Layout {cal.layout}, picture {cal.frame[0]}x{cal.frame[1]}, circle {cal.circle}, boxes {list(cal.status)}"
    )
    if (
        input(
            "Do the drawn circle and boxes sit exactly on the minimap and the health bar? Type yes: "
        )
        .strip()
        .lower()
        != "yes"
    ):
        print("Not confirmed.")
        return 1
    cal.confirmed = True
    cal.save(argv[1])
    print("Confirmed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
