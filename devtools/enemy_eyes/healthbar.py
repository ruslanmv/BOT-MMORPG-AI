"""Find the red health bars above monsters: colour and shape only, no network, a few milliseconds.

    python devtools/enemy_eyes/healthbar.py <picture> [--settings bar.json]

It sees a monster only once the game shows its bar, so it is the first alarm and the helper for labels, not the detector.
The numbers in ``Bar`` are a first guess and were never checked on a real Genshin picture: check them on the PC, save them as
JSON, and count wrong and missed bars on at least 100 pictures before anything relies on it.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Bar:
    """Sizes are shares of the picture's height, so they fit every resolution."""

    hue: int = 7  # degrees / 2 around red
    least_colour: int = 130
    least_light: int = 150
    thin: float = 0.0025
    thick: float = 0.014
    short: float = 0.012  # an almost empty bar
    long: float = 0.16
    full: float = 0.75  # share of the box that is really red
    wide: float = 2.5  # at least this many times wider than high
    ignore: tuple = (
        (0.0, 0.0, 0.2, 0.3),
        (0.3, 0.88, 0.7, 1.0),
        (0.85, 0.0, 1.0, 1.0),
    )  # minimap, own health, team and skills: x0, y0, x1, y1

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text()))

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=1))


def find(bgr, bar: Bar = Bar()) -> list:
    """Boxes (x0, y0, x1, y1), 0..1 of the picture, the longest bar first."""
    H, W = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = (
        ((h <= bar.hue) | (h >= 180 - bar.hue))
        & (s >= bar.least_colour)
        & (v >= bar.least_light)
    ).astype(np.uint8)
    for x0, y0, x1, y1 in bar.ignore:
        red[int(y0 * H) : int(y1 * H), int(x0 * W) : int(x1 * W)] = 0
    out = []
    for x, y, w, t, area in cv2.connectedComponentsWithStats(red, connectivity=8)[2][
        1:
    ]:
        if not (
            max(2, bar.thin * H) <= t <= bar.thick * H
            and bar.short * H <= w <= bar.long * H
        ):
            continue
        if w >= bar.wide * t and area >= bar.full * w * t:
            out.append((x / W, y / H, (x + w) / W, (y + t) / H))
    return sorted(out, key=lambda b: b[0] - b[2])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("picture")
    ap.add_argument("--settings")
    a = ap.parse_args(argv)
    im = cv2.imread(a.picture)
    if im is None:
        raise SystemExit("this picture cannot be read")
    print(
        json.dumps(
            [
                [round(float(v), 4) for v in b]
                for b in find(im, Bar.load(a.settings) if a.settings else Bar())
            ]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
