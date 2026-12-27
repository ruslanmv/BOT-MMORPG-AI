"""Fast checks for a character walking in a game: stuck, wall, and not walking any more. No AI model, a few ms each.

Stuck: keys were held, but the minimap position hardly moved. Wall: stuck, and the scene picture hardly changed either
(walking against something; a fight or a cut scene changes the picture). Both are judged over a short window of
(time, position, scene) samples while a walking key is held. Thresholds were set on the first live walks of 2026-12-27
(a free walk moved 2.5-8 minimap pixels per 1.5 s step; blocked steps moved 0.5-1.2) and are checked by tests.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class Rules:
    window_s: float = 1.5  # judged over this much walking
    stuck_px: float = 1.5  # moved less than this on the minimap in the window: stuck
    still_scene: float = 4.0  # mean grey change of the small scene below this: the view did not move either
    min_samples: int = 4


def scene_change(a, b) -> float:
    """Mean grey difference of two small scene pictures, 0..255 (the middle only: the HUD at the edges stays put)."""
    if a is None or b is None:
        return math.inf
    g = [cv2.cvtColor(cv2.resize(x, (96, 54), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32) for x in (a, b)]  # fmt: skip
    return float(np.abs(g[0][10:44, 16:80] - g[1][10:44, 16:80]).mean())


@dataclass
class Walk:
    """Samples of one walk. ``add`` while a walking key is held; ``reset`` when the keys change or are let go."""

    rules: Rules = field(default_factory=Rules)
    samples: deque = field(default_factory=lambda: deque(maxlen=64))

    def reset(self) -> None:
        self.samples.clear()

    def add(self, t: float, pos, scene=None) -> None:
        self.samples.append((t, None if pos is None else np.asarray(pos, float), scene))

    def _window(self):
        if not self.samples:
            return []
        end = self.samples[-1][0]
        return [s for s in self.samples if end - s[0] <= self.rules.window_s + 1e-9]

    def judge(self) -> dict:
        """{"stuck": bool, "wall": bool, "moved_px", "scene_change", "why"}; nothing is decided on too little walking."""
        w = self._window()
        out = {
            "stuck": False,
            "wall": False,
            "moved_px": None,
            "scene_change": None,
            "why": "walking",
        }
        if (
            len(w) < self.rules.min_samples
            or w[-1][0] - w[0][0] < self.rules.window_s * 0.8
        ):
            out["why"] = "not enough walking to judge"
            return out
        pts = [p for _, p, _ in w if p is not None]
        if len(pts) < self.rules.min_samples:
            out["why"] = "the minimap could not be read"
            return out
        moved = float(np.linalg.norm(pts[-1] - pts[0]))
        change = scene_change(w[0][2], w[-1][2])
        out |= {
            "moved_px": round(moved, 2),
            "scene_change": None if math.isinf(change) else round(change, 2),
        }
        if moved < self.rules.stuck_px:
            out["stuck"] = True
            out["wall"] = change < self.rules.still_scene
            out["why"] = (
                "walking against a wall"
                if out["wall"]
                else "stuck, but the view moves (turning, a fight, water?)"
            )
        return out


class Blocked:
    """Where walls were met: a way from near there is not tried again."""

    def __init__(self, near_px: float = 10.0):
        self.near_px, self.walls = near_px, []

    def add(self, pos, way_deg: float) -> None:
        self.walls.append((np.asarray(pos, float), float(way_deg)))

    def blocked(self, pos, way_deg: float, wide: float = 50.0) -> bool:
        pos = np.asarray(pos, float)
        return any(np.linalg.norm(p - pos) < self.near_px and abs((w - way_deg + 180) % 360 - 180) <= wide for p, w in self.walls)  # fmt: skip


def judge_step(
    moved_px, seconds: float, scene_before, scene_after, rules: Rules = Rules()
) -> dict:
    """The same judgement for one whole step (a picture before and one after), when nothing was sampled in between."""
    out = {
        "stuck": False,
        "wall": False,
        "moved_px": moved_px,
        "scene_change": None,
        "why": "walking",
    }
    if moved_px is None:
        out["why"] = "the minimap could not be read"
        return out
    change = scene_change(scene_before, scene_after)
    out["scene_change"] = None if math.isinf(change) else round(change, 2)
    if moved_px < rules.stuck_px * seconds / rules.window_s:
        out["stuck"] = True
        out["wall"] = change < rules.still_scene
        out["why"] = (
            "walking against a wall"
            if out["wall"]
            else "stuck, but the view moves (turning, a fight, water?)"
        )
    return out


def enemy_bars(full) -> list:
    """Red health bars of enemies in the game picture: (x, y, w, h) in its pixels. Measured 2026-12-27 on Genshin: a
    level-3 hilichurl's bar is about 50 x 5 pixels at 1280 wide, hue 0, saturation 165, full brightness. The HUD at the
    edges is left out. Found on 1 of 1 pictures with an enemy, none on 4 without."""
    h, w = full.shape[:2]
    hsv = cv2.cvtColor(full, cv2.COLOR_BGR2HSV).astype(np.int16)
    red = (
        ((hsv[..., 0] <= 8) | (hsv[..., 0] >= 172))
        & (hsv[..., 1] > 110)
        & (hsv[..., 2] > 170)
    ).astype(np.uint8)
    red[: int(h * 0.12)] = 0
    red[int(h * 0.85) :] = 0
    red[:, int(w * 0.80) :] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(red)
    k = 1280 / w
    return [tuple(int(v) for v in st[i][:4]) for i in range(1, n)
            if 25 <= st[i][2] * k <= 90 and 2 <= st[i][3] * k <= 7 and st[i][4] >= 0.7 * st[i][2] * st[i][3]]  # fmt: skip
