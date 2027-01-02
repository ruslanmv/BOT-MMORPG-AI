"""The picture player's eyes and its small neural network: picture in, keys out. Nothing else goes in."""

from __future__ import annotations

from collections import deque

import os
import cv2
import numpy as np
import torch
from torch import nn

W, H = 160, 90
TOP = 18  # the rows above (sky, clock and fish count) are cut off: they say nothing about the way


def small(img) -> np.ndarray:
    return cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)[TOP:]


WAYS = (-80, -50, -30, -15, 0, 15, 30, 50, 80)  # degrees from where the penguin slides now


class Net(nn.Module):
    """Two pictures (now and a fifth of a second ago) -> how good nine ways are, paddle, brake."""

    def __init__(self):
        super().__init__()

        def layer(a, b, k):
            return nn.Sequential(nn.Conv2d(a, b, k, 2, k // 2), nn.BatchNorm2d(b), nn.ReLU())

        self.eyes = nn.Sequential(layer(6, 24, 5), layer(24, 40, 3), layer(40, 64, 3), layer(64, 80, 3))  # 80 x 5 x 10
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(80 * 5 * 10, 128), nn.ReLU(), nn.Linear(128, 11))  # fmt: skip

    def forward(self, x):
        y = self.head(self.eyes(x))
        return y[:, :9], y[:, 9], y[:, 10]

OFTEN = np.array([0.03, 0.05, 0.10, 0.18, 0.30, 0.17, 0.09, 0.05, 0.03]) ** 0.5  # how often each way was best in the calm lessons, softened


def steer(sure: np.ndarray) -> float:
    """Left around a tree or right around it, never the middle: the best way and its neighbours count, the far side does not."""
    p = np.exp(sure - sure.max())
    how = os.environ.get("ETR_STEER", "fair")
    if how == "fair":  # "straight on" is the most common answer in the lessons: count every way against how common it is
        p = p / OFTEN
    if how == "mean":
        return max(-1.0, min(1.0, 1.5 * np.radians(float((p * np.array(WAYS)).sum() / p.sum()))))
    k = int(p.argmax())
    near = slice(max(0, k - 1), k + 2)
    way = float((p[near] * np.array(WAYS)[near]).sum() / p[near].sum())
    return max(-1.0, min(1.0, 1.5 * np.radians(way)))


def ready(now, before) -> torch.Tensor:
    x = np.concatenate([now, before], -1)
    return torch.from_numpy(x.astype(np.float32) / 127.5 - 1).movedim(-1, -3)


class Pulse:
    """Keys are only on or off: half steering becomes short presses, on half of the time."""

    def __init__(self):
        self.owed = 0.0

    def __call__(self, turn: float) -> int:
        if abs(turn) < 0.08:
            self.owed = 0.0
            return 0
        self.owed += turn
        key = 1 if self.owed > 0.5 else -1 if self.owed < -0.5 else 0
        self.owed -= key
        return key


def gauge(small_img) -> int:
    """How far the round speed gauge is filled, read from the small picture: about 20 at walking pace, 110 at full speed."""
    p = small_img[40:72, 126:160].astype(np.int16)
    return int((np.maximum(p[..., 0], p[..., 1]) - p[..., 2] > 90).sum())


class Wander:
    """Slow for a long time means caught in a pit: turn away for a moment, go straight on, then let the network drive again."""

    SLOW, AFTER = 38, 120  # gauge; looks (twenty a second)

    def __init__(self):
        self.rng, self.slow, self.plan = np.random.default_rng(1), 0, []
        self.looks, self.side, self.backs, self.back_at = 0, 1.0, 0, -9999

    def put_back(self):
        """Put back before the same fork: start to the other side this time, further on every repeat (up to three seconds)."""
        self.backs = self.backs + 1 if self.looks - self.back_at < 800 else 1
        self.back_at, self.slow, self.side = self.looks, 0, -self.side
        turn = min(24, 6 + 5 * self.backs)
        self.plan = [0.0] * min(45, 10 + 10 * self.backs) + [self.side] * turn

    def __call__(self, img):
        self.looks += 1
        if self.plan:
            return self.plan.pop()
        self.slow = self.slow + 1 if gauge(img) < self.SLOW else max(0, self.slow - 3)
        if self.slow > self.AFTER:
            self.slow = self.AFTER // 2
            side, turn, go = self.rng.choice([-1.0, 1.0]), int(self.rng.integers(10, 50)), int(self.rng.integers(20, 90))
            self.plan = [0.0] * go + [float(side)] * turn
        return None


class Eye:
    """Drives: one small picture -> (steer -1..1, paddle, brake)."""

    def __init__(self, file, gap=4, wander=True):
        self.wander = Wander() if wander else lambda img: None
        torch.set_num_threads(1)
        self.net = Net()
        self.net.load_state_dict(torch.load(file, weights_only=True, map_location="cpu"))
        self.net.eval()
        self.old = deque(maxlen=gap + 1)

    def put_back(self):
        if isinstance(self.wander, Wander):
            self.wander.put_back()

    def __call__(self, img):
        self.old.append(img)
        away = self.wander(img)
        if away is not None:
            return away, True, False
        with torch.inference_mode():
            t, p, b = self.net(ready(img, self.old[0])[None])
        return steer(t[0].numpy()), bool(p[0] > 0), bool(b[0] > 0)
