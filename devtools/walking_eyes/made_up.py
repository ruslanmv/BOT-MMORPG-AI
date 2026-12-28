"""Made-up skill corners over real textures: only to see that the scripts work and what breaks them. The game's own pictures decide (icon_check.py).

python devtools/walking_eyes/made_up.py FOLDER_WITH_ANY_LAND_PICTURES
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map")]
import explore_live as ex  # noqa: E402
from icons import Icons  # noqa: E402


def icons(im, r, dim=1.0, only_keys=False) -> None:
    """Two round skills (a leaf and a star) and their keys in a 1920x1080 picture, half see-through."""
    lay = np.zeros(im.shape[:2], np.uint8)
    disc = lay.copy()
    if not only_keys:
        for x, y, s in ((1730, 975, 42), (1845, 955, 54)):
            cv2.circle(disc, (x, y), s, 90, -1, cv2.LINE_AA)
            cv2.circle(lay, (x, y), s, 130, 2, cv2.LINE_AA)
        cv2.ellipse(lay, (1730, 975), (24, 11), -40, 0, 360, 235, 4, cv2.LINE_AA)
        cv2.line(lay, (1712, 990), (1748, 960), 235, 3, cv2.LINE_AA)
        p = [(1845 + (34 if k % 2 == 0 else 13) * np.sin(k * np.pi / 5), 955 - (34 if k % 2 == 0 else 13) * np.cos(k * np.pi / 5)) for k in range(10)]  # fmt: skip
        cv2.polylines(lay, [np.array(p, np.int32)], True, 235, 4, cv2.LINE_AA)
        for t, x in (("E", 1722), ("Q", 1835)):
            cv2.putText(lay, t, (x, 1050), 0, 0.8, 240, 2, cv2.LINE_AA)
    a = (disc / 255)[..., None] * 0.55
    im[:] = (im * (1 - a)).astype(np.uint8)
    b = (lay / 255)[..., None] * dim
    im[:] = np.clip(im * (1 - b) + 250 * b, 0, 255).astype(np.uint8)


def main(folder: str) -> None:
    r = np.random.default_rng(5)
    lands = [cv2.imread(str(p)) for p in sorted(Path(folder).glob("*.jpg"))[:240]]
    lands = [x for x in lands if x is not None]

    def land(bright=1.0):
        x = lands[int(r.integers(len(lands)))]
        h, w = x.shape[:2]
        k = r.uniform(0.25, 1.0)  # near bushes are large, far ones small
        ch, cw = int(h * k), int(w * k)
        i, j = int(r.integers(h - ch + 1)), int(r.integers(w - cw + 1))
        x = cv2.resize(x[i : i + ch, j : j + cw], (1920, 1080), interpolation=cv2.INTER_CUBIC)  # fmt: skip
        return np.clip(x * bright, 0, 255).astype(np.uint8)

    eyes, hud = Icons(), None
    for _ in range(8):
        im = land(r.uniform(0.5, 1.2))
        icons(im, r)
        eyes.learn(im)
        c = ex.Hud.corner(im)
        hud = hud or ex.Hud(c)
        hud.refs = (hud.refs + [c])[-8:]
    for name, on, dim, bright in (("day", 1, 1, 1.0), ("night", 1, 0.8, 0.25), ("very bright", 1, 1, 1.9), ("skills greyed", 1, 0.55, 1.0), ("no icons, day", 0, 1, 1.0), ("no icons, bright", 0, 1, 1.9)):  # fmt: skip
        old, new = [], []
        for _ in range(80):
            im = land(bright)
            if on:
                icons(im, r, dim)
            old.append(hud.score(im))
            new.append(eyes.score(im))
        old, new = np.array(old), np.array(new)
        print(f"{name:18} today >= 0.55: {(old >= 0.55).mean():4.0%} (lowest {old.min():.2f})   icons >= 0.5: {(new >= 0.5).mean():4.0%} (from {new.min():.2f} to {new.max():.2f})")  # fmt: skip


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) > 1 else sys.exit(__doc__)
