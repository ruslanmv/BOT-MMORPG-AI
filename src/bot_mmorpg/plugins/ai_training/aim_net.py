"""MobileNetV3 with a second answer: where to point the mouse.

A picture model usually squeezes the whole picture into one list of numbers before it answers. That is fine for "press
W", but "click the enemy" needs *where*, and exactly that is lost. Here the same MobileNetV3-Small also gives a map of
the picture (20 x 12 fields); the brightest field is where the player would point. The base model is unchanged, only
this small extra part is new (about 45,000 numbers), and only the "all my keys + mouse" AIs use it.

Outputs are one flat list, like every model of the app: first the usual answers, then the map, row by row.
"""

from __future__ import annotations

from typing import Tuple

import numpy as np

ARCHITECTURE = "mobilenet_v3_aim"
GRID = (20, 12)  # fields across and down
CELLS = GRID[0] * GRID[1]


def build_model(num_outputs: int, pretrained: bool = False):
    """``num_outputs`` counts everything, the map included."""
    import torch
    from torch import nn

    from bot_mmorpg.scripts.models_pytorch import get_model

    class AimNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.base = get_model("mobilenet_v3", num_actions=num_outputs - CELLS, pretrained=pretrained)  # fmt: skip
            wide = 48
            self.fine = nn.Conv2d(
                24, wide, 1
            )  # small things: features at 1/8 of the picture
            self.mid = nn.Conv2d(48, wide, 1)  # their surroundings: 1/16
            self.whole = nn.Linear(576, wide)  # the situation: the whole picture
            self.mix = nn.Sequential(
                nn.BatchNorm2d(wide), nn.Hardswish(), nn.Conv2d(wide, wide, 3, padding=1, groups=wide),
                nn.Conv2d(wide, wide, 1), nn.BatchNorm2d(wide), nn.Hardswish(), nn.Conv2d(wide, 1, 1),
            )  # fmt: skip

        def forward(self, x):
            net = self.base.backbone
            fine = mid = None
            for i, layer in enumerate(net.features):
                x = layer(x)
                if i == 3:
                    fine = x
                elif i == 8:
                    mid = x
            whole = torch.flatten(net.avgpool(x), 1)
            answers = net.classifier(whole)
            size = fine.shape[-2:]
            m = self.fine(fine) + nn.functional.interpolate(self.mid(mid), size=size, mode="nearest")  # fmt: skip
            m = self.mix(m + self.whole(whole)[:, :, None, None])
            if size != (GRID[1], GRID[0]):
                m = nn.functional.adaptive_avg_pool2d(m, (GRID[1], GRID[0]))
            return torch.cat([answers, torch.flatten(m, 1)], 1)

    return AimNet()


def cells(xy: np.ndarray) -> np.ndarray:
    """Places (N, 2), each 0..1 -> field numbers."""
    # int64, not int: numpy's int is 32 bits on Windows and torch's loss refuses it
    gx = np.clip((xy[:, 0] * GRID[0]).astype(np.int64), 0, GRID[0] - 1)
    gy = np.clip((xy[:, 1] * GRID[1]).astype(np.int64), 0, GRID[1] - 1)
    return gy * GRID[0] + gx


def point(scores: np.ndarray) -> np.ndarray:
    """Map scores (N, fields) -> places (N, 2): the brightest field, fine-tuned by the fields around it."""
    n = len(scores)
    g = scores.reshape(n, GRID[1], GRID[0]).astype(np.float64)
    out = np.empty((n, 2))
    for i in range(n):
        y, x = np.unravel_index(int(np.argmax(g[i])), g[i].shape)
        y0, x0 = max(0, y - 1), max(0, x - 1)
        part = g[i, y0 : y + 2, x0 : x + 2]
        w = np.exp(part - part.max())
        w /= w.sum()
        ys, xs = np.mgrid[y0 : y0 + part.shape[0], x0 : x0 + part.shape[1]]
        out[i] = ((w * (xs + 0.5)).sum() / GRID[0], (w * (ys + 0.5)).sum() / GRID[1])
    return out


def report(scores: np.ndarray, xy: np.ndarray, usual: Tuple[float, float]) -> dict:
    """How often the AI points where the player pointed (closer than 7% of the picture), next to one fixed place."""
    if not len(xy):
        return {"clicks": 0, "right_place": 0.0, "always_same_place": 0.0}

    def near(p) -> float:
        d = np.hypot(p[:, 0] - xy[:, 0], (p[:, 1] - xy[:, 1]) * 9 / 16)
        return round(float((d <= 0.07).mean()), 4)

    return {
        "clicks": int(len(xy)),
        "right_place": near(point(scores)),
        "always_same_place": near(np.tile(np.asarray(usual, float), (len(xy), 1))),
    }
