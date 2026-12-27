"""Read the game's own numbers (time and fish) from the picture. Used for scoring, not by the player."""

from __future__ import annotations

from pathlib import Path

import numpy as np

FILE = Path(__file__).with_name("digits.npy")
TOP, H, W = 15, 28, 20  # rows of the digits; size of one digit (640x360 picture)
TIME_X, FISH_X = (49, 71, 115, 137), (509, 531, 554)


def cells(img, xs, dx=0):
    g = img[TOP : TOP + H].min(2).astype(np.float32)
    return [g[:, x + dx : x + dx + W] for x in xs]


class Hud:
    def __init__(self):
        a = np.load(FILE, allow_pickle=False).astype(np.float32)
        self.mean, self.steady = a[0], a[1] > 0  # look of 0..9, and where it does not depend on the sky  # fmt: skip

    def number(self, img, xs):
        """The digits, or None when one of them does not fit (menu, white-out)."""
        out = []
        for shifts in zip(*(cells(img, xs, dx) for dx in (-2, -1, 0, 1, 2))):
            e = [min(np.abs(c - m)[s].mean() for c in shifts) for m, s in zip(self.mean, self.steady)]  # fmt: skip
            k = int(np.argmin(e))
            if e[k] > 24 or sorted(e)[1] - e[k] < 6:
                return None
            out.append(k)
        return out

    def time(self, img):
        d = self.number(img, TIME_X)
        return None if d is None else 600 * d[0] + 60 * d[1] + 10 * d[2] + d[3]

    def fish(self, img):
        d = self.number(img, FISH_X)
        return None if d is None else 100 * d[0] + 10 * d[1] + d[2]
