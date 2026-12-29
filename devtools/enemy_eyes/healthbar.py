"""Find the red health bars above monsters: colour and shape only, no network, a few milliseconds.

    python devtools/enemy_eyes/healthbar.py find <picture> [--settings bar.json]
    python devtools/enemy_eyes/healthbar.py sheet <folder>                                 # numbered overviews to look at
    python devtools/enemy_eyes/healthbar.py sort <folder> --bars 3,17-20 --unsure 5 --out <folder>   # into bar/ and no-bar/
    python devtools/enemy_eyes/healthbar.py check --with-bar <folder> --without <folder>    # must pass before any fight

It sees a monster only once the game shows its bar, so it is the first alarm and the helper for labels, not the detector.
The numbers in ``Bar`` come from one real bar the PC session measured on 2026-12-27 (a level-3 hilichurl: about 50 x 5 of 1280 x 720
pixels, saturation 165, full light); it was right on 1 picture with a bar and 4 without. That is far too little to rely on:
``check`` wants 50 and 50.
"""

from __future__ import annotations

import argparse
import json
import shutil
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
    # a big enemy close by (measured live 2026-12-28: 131 x 8 and 191 x 11 at 720p, missed before): longer and thicker, but clearly a bar
    near_thick: float = 0.0165
    near_long: float = 0.29
    near_wide: float = 8.0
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
    out = []
    for x, y, w, t, area in cv2.connectedComponentsWithStats(red, connectivity=8)[2][
        1:
    ]:
        # a long bar may reach under the team list: only where it begins counts (cut in two, it was no bar any more)
        if any(x0 <= x / W < x1 and y0 <= (y + t / 2) / H < y1 for x0, y0, x1, y1 in bar.ignore):  # fmt: skip
            continue
        if t < max(2, bar.thin * H) or w < bar.short * H or area < bar.full * w * t:
            continue
        usual = t <= bar.thick * H and w <= bar.long * H and w >= bar.wide * t
        near = (
            t <= bar.near_thick * H
            and w <= bar.near_long * H
            and w >= bar.near_wide * t
        )
        if usual or near:
            out.append((x / W, y / H, (x + w) / W, (y + t) / H))
    return sorted(out, key=lambda b: b[0] - b[2])


def _pictures(folder) -> list:
    return [
        f
        for f in sorted(Path(folder).iterdir())
        if f.suffix.lower() in (".png", ".jpg", ".jpeg")
        and not f.name.startswith("sheet_")
    ]


def sheet(folder, columns=3, rows=4) -> list:
    """Numbered overviews. They never show what the finder thinks: who sorts must judge with their own eyes."""
    files, out = _pictures(folder), []
    for k in range(0, len(files), columns * rows):
        page = np.zeros((rows * 270, columns * 480, 3), np.uint8)
        for i, f in enumerate(files[k : k + columns * rows]):
            y, x = i // columns * 270, i % columns * 480
            page[y : y + 270, x : x + 480] = cv2.resize(
                cv2.imread(str(f)), (480, 270), interpolation=cv2.INTER_AREA
            )
            cv2.putText(
                page,
                str(k + i + 1),
                (x + 8, y + 262),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (0, 255, 255),
                2,
            )
        out.append(Path(folder) / f"sheet_{k // (columns * rows) + 1:02d}.png")
        cv2.imwrite(str(out[-1]), page)
    return out


def _numbers(text) -> set:
    out = set()
    for part in filter(None, (text or "").replace(" ", "").split(",")):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def sort(folder, bars, unsure, out) -> dict:
    """Copies the pictures into ``bar/`` and ``no-bar/``; the unsure ones into neither."""
    files, bars, unsure = _pictures(folder), _numbers(bars), _numbers(unsure)
    if (bars | unsure) - set(range(1, len(files) + 1)) or bars & unsure:
        raise SystemExit(
            f"numbers must be 1-{len(files)}, and none may be both a bar and unsure"
        )
    n = {"bar": 0, "no-bar": 0}
    for i, f in enumerate(files, 1):
        if i not in unsure:
            kind = "bar" if i in bars else "no-bar"
            (Path(out) / kind).mkdir(parents=True, exist_ok=True)
            shutil.copy2(
                f, Path(out) / kind / f"{Path(folder).resolve().parent.name}_{f.name}"
            )
            n[kind] += 1
    return n


def check(with_bar, without) -> dict:
    """The rule: at least 50 pictures of each kind; a bar found on 80%; a wrong bar on at most 2%."""

    def read(folder):
        for f in _pictures(folder):
            image = cv2.imread(str(f))
            if image is not None:
                yield image

    return check_images(read(with_bar), read(without))


def check_images(with_bar, without) -> dict:
    """Stream full-resolution frames one at a time, including those reviewed in place."""

    def share(images):
        count = hits = 0
        for image in images:
            count += 1
            hits += bool(find(image))
        return count, hits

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
    c.add_argument(
        "--with-bar",
        required=True,
        help="pictures a person looked at: a red bar above an enemy is there",
    )
    c.add_argument(
        "--without", required=True, help="pictures a person looked at: none is there"
    )
    c.add_argument(
        "--out",
        default=str(
            Path(__file__).resolve().parents[2]
            / ".dev-data"
            / "enemy_eyes"
            / "bars_checked.json"
        ),
    )
    o = sub.add_parser("sheet")
    o.add_argument("folder")
    t = sub.add_parser("sort")
    t.add_argument("folder")
    t.add_argument(
        "--bars", default="", help="numbers from the sheets, for example 3,17-20"
    )
    t.add_argument("--unsure", default="")
    t.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "sheet":
        print("\n".join(map(str, sheet(a.folder))))
        return 0
    if a.cmd == "sort":
        print(json.dumps(sort(a.folder, a.bars, a.unsure, a.out)))
        return 0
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
