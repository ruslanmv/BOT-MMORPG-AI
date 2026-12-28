"""Where is this minimap picture on ground seen before? Feature matching with honest tests; it may answer "no"."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np
from calibrate import CROP, RING

C = CROP / 2


@dataclass(frozen=True)
class Rules:
    """Tuned on development areas only. ``config hash`` in every result covers these numbers."""

    features: int = 260
    ratio: float = 0.82  # best match must beat the second best
    near: float = 3.0  # pixels: a match agrees with the move
    inliers: int = 14
    share: float = 0.35  # of the matches must agree
    spread: float = 20.0  # pixels: agreeing points must not sit in one spot
    rest: float = 1.8  # pixels: average error of the agreeing points
    zoom: float = 0.04  # the map scale may differ by this much
    tilt: float = 4.0  # degrees, only for a map that always points north


@dataclass
class Look:
    """Features of one minimap picture; ``xy`` is measured from the player."""

    xy: np.ndarray
    des: Optional[np.ndarray]


@dataclass
class Pose:
    x: float
    y: float
    turn: float  # radians, of the map picture
    inliers: int
    rest: float

    @property
    def at(self):
        return np.array([self.x, self.y])


_sift: dict = {}


def look(crop, rules=Rules(), faint: bool = False) -> Look:
    """Ring, arrow, icons and bright text are left out: only the ground counts. ``faint``: also marks that hardly stand out."""
    s = _sift.setdefault(
        (rules.features, faint),
        cv2.SIFT_create(
            nfeatures=rules.features, contrastThreshold=0.012 if faint else 0.02
        ),
    )
    mask = np.zeros((CROP, CROP), np.uint8)
    cv2.circle(mask, (int(C), int(C)), RING - 9, 255, -1)
    cv2.circle(mask, (int(C), int(C)), 14, 0, -1)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    icon = ((hsv[..., 1] > 190) & (hsv[..., 2] > 190)).astype(np.uint8)
    icon = cv2.dilate(
        cv2.morphologyEx(icon, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)),
        np.ones((9, 9), np.uint8),
    )
    mask[icon > 0] = 0
    k, d = s.detectAndCompute(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), mask)
    if not k:
        return Look(np.zeros((0, 2), np.float32), None)
    return Look(np.array([p.pt for p in k], np.float32) - C, d)


_bf = cv2.BFMatcher(cv2.NORM_L2)


def match(new: Look, world_xy, des, *, turning=False, rules=Rules()) -> Optional[Pose]:
    """The place of ``new`` on known ground (points in map coordinates), or None when the evidence is weak."""
    if new.des is None or des is None or len(new.xy) < rules.inliers or len(des) < rules.inliers:  # fmt: skip
        return None
    pairs = _bf.knnMatch(new.des, des, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < rules.ratio * p[1].distance]  # fmt: skip
    if len(good) < rules.inliers:
        return None
    a = new.xy[[g.queryIdx for g in good]].astype(np.float64)
    b = np.asarray(world_xy)[[g.trainIdx for g in good]].astype(np.float64)
    if turning:
        cv2.setRNGSeed(7)
        m, _ = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=rules.near, maxIters=600)  # fmt: skip
        if m is None:
            return None
        zoom, turn = math.hypot(m[0, 0], m[1, 0]), math.atan2(m[1, 0], m[0, 0])
        if abs(zoom - 1) > rules.zoom:
            return None
        move, error = m[:, 2], np.linalg.norm(a @ m[:, :2].T + m[:, 2] - b, axis=1)
    else:  # north stays up: only a shift is possible, so every match votes for one
        d, turn = b - a, 0.0
        n = (np.linalg.norm(d[:, None] - d[None], axis=2) < rules.near).sum(1)
        move = d[int(n.argmax())]
        for _ in range(3):
            ok = np.linalg.norm(d - move, axis=1) < rules.near
            move = d[ok].mean(0)
        error = np.linalg.norm(d - move, axis=1)
    ok = error < rules.near
    k = int(ok.sum())
    if k < rules.inliers or k < rules.share * len(good):
        return None
    if min(a[ok].std(0)) < rules.spread * 0.5 or np.linalg.norm(a[ok].std(0)) < rules.spread:  # fmt: skip
        return None
    rest = float(error[ok].mean())
    if rest > rules.rest:
        return None
    return Pose(float(move[0]), float(move[1]), turn, k, rest)


def shifts(new: Look, old: Look, rules=Rules()):
    """Every single match as a shift of the map, and which mark of ``new`` it belongs to (no decision here)."""
    none = np.zeros((0, 2)), np.zeros(0, int)
    if new.des is None or old.des is None or len(old.des) < 2:
        return none
    good = [p[0] for p in _bf.knnMatch(new.des, old.des, k=2) if len(p) == 2 and p[0].distance < rules.ratio * p[1].distance]  # fmt: skip
    if not good:
        return none
    q = np.array([g.queryIdx for g in good])
    return np.asarray(old.xy)[[g.trainIdx for g in good]].astype(float) - new.xy[q], q


def view(scene):
    """A small grey fingerprint of the scene picture, or None when nothing can be seen (mist, a wall, the ground)."""
    if scene is None:
        return None
    g = cv2.resize(cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)  # fmt: skip
    return None if g.std() < 7 else g


def alike(a, b, slide=9) -> float:
    """How well two views fit, -1..1, when one may be turned a little to the side."""
    if a is None or b is None:
        return 0.0
    return float(cv2.matchTemplate(a, b[:, slide:-slide], cv2.TM_CCOEFF_NORMED).max())
