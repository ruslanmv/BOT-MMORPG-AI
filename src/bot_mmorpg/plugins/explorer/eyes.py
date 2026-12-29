"""Tested explorer, part of the app. Do not edit: written by devtools/explore/to_app.py from explore/maze_eyes.py
at 251e531, the version that passed its final (docs/explore-engine.md)."""

from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn


class Eyes(nn.Module):
    def __init__(self, dims: int = 64):
        super().__init__()
        c, layers = 3, []
        for n in (24, 48, 96, 128):
            layers += [
                nn.Conv2d(c, n, 3, 2, 1, bias=False),
                nn.BatchNorm2d(n),
                nn.ReLU(inplace=True),
            ]
            c = n
        self.body = nn.Sequential(
            *layers, nn.AdaptiveAvgPool2d((3, 5)), nn.Flatten()
        )  # keeps what is where
        self.look, self.ways = nn.Linear(128 * 15, dims), nn.Linear(128 * 15, 2)

    def forward(self, x):
        h = self.body(x)
        w = self.ways(h)
        return (
            F.normalize(self.look(h), dim=1),
            w[:, 0],
            w[:, 1],
        )  # metres as a logarithm: exact near walls


def tensor(pics: np.ndarray) -> torch.Tensor:
    pics = np.array(pics)  # a copy: pictures from the screen are read-only
    return (
        torch.from_numpy(np.ascontiguousarray(pics))
        .permute(0, 3, 1, 2)
        .float()
        .div_(255)
        .sub_(0.45)
        .div_(0.25)
    )
