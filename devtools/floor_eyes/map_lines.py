"""Rocks and cliffs from the small map: Genshin draws their edges as thin dark lines. Free of any training."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
import explore_live as ex  # noqa: E402

MID = 96
_y, _x = np.mgrid[:192, :192]
FAR = np.hypot(_x - MID, _y - MID)


def lines(crop, wide=7) -> np.ndarray:
    """0..1 for each pixel: how much darker than the ground on both sides (thin dark things only: a black top-hat). The light cone of
    the camera and the colour of the land do not matter, because each pixel is compared with its neighbours."""
    v = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (wide, wide))
    hat = cv2.morphologyEx(v, cv2.MORPH_BLACKHAT, k).astype(np.float32)
    near = cv2.blur(v.astype(np.float32), (15, 15)) + 1
    out = np.clip(hat / near / 0.45, 0, 1)
    out[(FAR > 78) | (FAR < 9)] = 0  # the rim, her own arrow
    water = ex.colours(crop)[1].astype(np.uint8)
    out[cv2.dilate(water, np.ones((7, 7), np.uint8)) > 0] = (
        0  # the shore has a line too, water is known already
    )
    return out


def ahead(line, way, near=9, far=22, half=3, at=(0.0, 0.0)) -> float:
    """The strongest line that lies across her way (compass degrees) between ``near`` and ``far`` map pixels: mean over the width of her
    body. ``at``: where she is now, in pixels from the middle of this map picture (an older one: her arrow hides the 9 pixels around her,
    and she needs 6 seconds for those)."""
    a = math.radians(way)
    r = np.arange(near, far)[:, None]
    s = np.arange(-half, half + 1)[None]
    x = MID + at[0] + r * math.sin(a) + s * math.cos(a)
    y = MID + at[1] - r * math.cos(a) + s * math.sin(a)
    v = cv2.remap(line, x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR)
    # a line may lie slanted: the best of three neighbouring rows for each column
    v = cv2.dilate(v, np.ones((3, 1), np.uint8))
    return float(v.mean(1).max())
