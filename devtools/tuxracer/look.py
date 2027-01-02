"""The picture player's eyes and its small neural network: picture in, keys out. Nothing else goes in."""

from __future__ import annotations

from collections import deque

import cv2
import numpy as np
import torch
from torch import nn

W, H = 160, 90
TOP = 18  # the rows above (sky, clock and fish count) are cut off: they say nothing about the way


def small(img) -> np.ndarray:
    return cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)[TOP:]


TURNS = (-1.0, -0.5, 0.0, 0.5, 1.0)


class Net(nn.Module):
    """Two pictures (now and a fifth of a second ago) -> how sure about five ways to steer, paddle, brake."""

    def __init__(self):
        super().__init__()

        def layer(a, b, k):
            return nn.Sequential(nn.Conv2d(a, b, k, 2, k // 2), nn.BatchNorm2d(b), nn.ReLU())

        self.eyes = nn.Sequential(layer(6, 24, 5), layer(24, 40, 3), layer(40, 64, 3), layer(64, 80, 3))  # 80 x 5 x 10
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(80 * 5 * 10, 128), nn.ReLU(), nn.Linear(128, 7))  # fmt: skip

    def forward(self, x):
        y = self.head(self.eyes(x))
        return y[:, :5], y[:, 5], y[:, 6]


def steer(sure: np.ndarray) -> float:
    """Left around a tree or right around it, never the middle: the surest way and its neighbours count, the far side does not."""
    p = np.exp(sure - sure.max())
    k = int(p.argmax())
    near = slice(max(0, k - 1), k + 2)
    return float((p[near] * np.array(TURNS)[near]).sum() / p[near].sum())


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


class Eye:
    """Drives: one small picture -> (steer -1..1, paddle, brake)."""

    def __init__(self, file, gap=4):
        torch.set_num_threads(1)
        self.net = Net()
        self.net.load_state_dict(torch.load(file, weights_only=True, map_location="cpu"))
        self.net.eval()
        self.old = deque(maxlen=gap + 1)

    def __call__(self, img):
        self.old.append(img)
        with torch.inference_mode():
            t, p, b = self.net(ready(img, self.old[0])[None])
        return steer(t[0].numpy()), bool(p[0] > 0), bool(b[0] > 0)
