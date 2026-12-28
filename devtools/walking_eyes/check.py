"""The walking screen, today's score against the icons' own strokes, on saved pictures. Prints numbers only; reads the PC's own pictures and writes nothing.

    python devtools/walking_eyes/check.py --learn WALKING_FOLDER --yes STANDING_OR_WALKING_FOLDER --no CLIMBING_FOLDER [--no SWIMMING] [--no MENU]

Folders of pictures somebody LOOKED at, any size (1920x1080 is better than the 640 ones). --learn: 5 to 12 pictures on which she surely walks, of the same character, at different places.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map")]
import explore_live as ex  # noqa: E402
from icons import Icons  # noqa: E402

TODAY = 0.55


def pictures(folder) -> list:
    p = sorted(x for x in Path(folder).iterdir() if x.suffix.lower() in (".png", ".jpg"))  # fmt: skip
    return [(x.name, whole(im) if x.stem.endswith("_corner") else im) for x in p if (im := cv2.imread(str(x))) is not None]  # fmt: skip


def whole(corner):
    """not_walking_NNNN_corner.png is the lower right 15 % of the picture in full size: back to where it was, the rest black."""
    h, w = (round(n / 0.15) for n in corner.shape[:2])
    full = np.zeros((h, w, 3), np.uint8)
    full[-corner.shape[0] :, -corner.shape[1] :] = corner
    return full


def at_size(im, size=(1920, 1080)):
    return im if im.shape[1] == size[0] else cv2.resize(im, size, interpolation=cv2.INTER_CUBIC)  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--learn", required=True)
    ap.add_argument("--yes", action="append", default=[])
    ap.add_argument("--no", action="append", default=[])
    a = ap.parse_args()
    eyes, hud = Icons(), None
    for _, im in pictures(a.learn):
        im = at_size(im)
        eyes.learn(im)
        if hud is None:
            hud = ex.Hud(ex.Hud.corner(im))
        else:
            hud.refs = (hud.refs + [ex.Hud.corner(im)])[-hud.keep :]
    m = eyes.always()
    print(f"learned from {len(eyes.looks)} pictures, strokes that are always there: {0 if m is None else int(m.sum())}")  # fmt: skip
    if m is None:
        sys.exit("too few: other pictures to learn from, please (the same character, daylight and night)")  # fmt: skip
    got = {True: [], False: []}
    for want, folders in ((True, a.yes), (False, a.no)):
        for f in folders:
            print(
                f"-- {Path(f).name}: should be {'walking' if want else 'NOT walking'}"
            )
            for name, im in pictures(f):
                im = at_size(im)
                old, new = hud.score(im), eyes.score(im)
                got[want].append((old, new))
                print(f"   {name:28} today {old:5.2f}   icons {new:5.2f}")
    y, n = np.array(got[True]).reshape(-1, 2), np.array(got[False]).reshape(-1, 2)
    print(f"\ntoday, {TODAY}: walking seen {int((y[:, 0] >= TODAY).sum())} of {len(y)}, wrongly walking {int((n[:, 0] >= TODAY).sum())} of {len(n)}")  # fmt: skip
    for t in (0.3, 0.4, 0.5, 0.6, 0.7):
        both = (y[:, 0] >= TODAY) | (y[:, 1] >= t), (n[:, 0] >= TODAY) | (n[:, 1] >= t)  # fmt: skip
        print(f"icons {t}: walking seen {int((y[:, 1] >= t).sum())}, wrongly {int((n[:, 1] >= t).sum())};  today or icons: {int(both[0].sum())}, wrongly {int(both[1].sum())}")  # fmt: skip


if __name__ == "__main__":
    main()
