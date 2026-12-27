"""Find the red health bars above monsters: colour and shape only, no network, a few milliseconds.

    python devtools/enemy_eyes/healthbar.py find <picture> [--settings bar.json]
    python devtools/enemy_eyes/healthbar.py check --with-bar <folder> --without <folder>    # must pass before any fight

It sees a monster only once the game shows its bar, so it is the first alarm and the helper for labels, not the detector.
The numbers in ``Bar`` come from one real bar the PC session measured on 2026-12-27 (a level-3 hilichurl: about 50 x 5 of 1280 x 720
pixels, saturation 165, full light); it was right on 1 picture with a bar and 4 without. That is far too little to rely on:
``check`` wants 50 and 50.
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

    hue: int = 8  # degrees / 2 around red
    least_colour: int = 110
    least_light: int = 170
    thin: float = 0.0028
    thick: float = 0.0098
    short: float = 0.034  # an almost empty bar is not seen
    long: float = 0.125
    full: float = 0.7  # share of the box that is really red
    wide: float = 2.5  # at least this many times wider than high
    # top, own health and skills, team: x0, y0, x1, y1
    ignore: tuple = ((0.0, 0.0, 1.0, 0.12), (0.0, 0.85, 1.0, 1.0), (0.8, 0.0, 1.0, 1.0))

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


def check(with_bar, without) -> dict:
    """The rule: at least 50 pictures of each kind; a bar found on 80%; a wrong bar on at most 2%."""

    def share(folder):
        files = [f for f in sorted(Path(folder).iterdir()) if f.suffix.lower() in (".png", ".jpg", ".jpeg")]
        ims = [im for im in (cv2.imread(str(f)) for f in files) if im is not None]
        return len(ims), sum(bool(find(im)) for im in ims)

    (n, found), (m, wrong) = share(with_bar), share(without)
    good = n >= 50 and m >= 50 and found >= 0.8 * n and wrong <= 0.02 * m
    return {"with_bar": n, "found": found, "without": m, "wrong": wrong, "pass": good}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("picture")
    f.add_argument("--settings")
    c = sub.add_parser("check")
    c.add_argument("--with-bar", required=True, help="pictures a person looked at: a red bar above an enemy is there")
    c.add_argument("--without", required=True, help="pictures a person looked at: none is there")
    c.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / ".dev-data" / "enemy_eyes" / "bars_checked.json"))
    a = ap.parse_args(argv)
    if a.cmd == "check":
        s = check(a.with_bar, a.without)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(s, indent=1))
        print(json.dumps(s))
        return 0 if s["pass"] else 1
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
