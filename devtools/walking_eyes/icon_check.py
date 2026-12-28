"""The walking screen, today's score against the icons' own strokes, on saved pictures. Prints numbers only; reads the PC's own pictures and writes nothing.

    python devtools/walking_eyes/icon_check.py --learn WALKING_FOLDER --yes STANDING_OR_WALKING_FOLDER --no CLIMBING_FOLDER [--no SWIMMING] [--no MENU]

Folders of pictures somebody LOOKED at, any size (1920x1080 is better than the 640 ones), or the explorer's not_walking_NNNN_corner.png. --learn: 5 to 12 pictures on which she surely walks, of the same character, at different places.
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
    got = [(x.name, cv2.imread(str(x))) for x in p]
    return [(n, whole(im) if "_corner" in n else im) for n, im in got if im is not None]


def whole(im):
    """``not_walking_NNNN_corner.png`` holds only the last 15 % of the width and the height: put it back where it was."""
    h, w = im.shape[:2]
    H, W = round(h / 0.15), round(w / 0.15)
    out = np.zeros((H, W, 3), np.uint8)
    out[H - h :, W - w :] = im
    return out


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
