"""Networks that play the mission world from the picture: one design, three ways to remember the recent past.

  mnv3       MobileNetV3-Small, one picture at a time (the app's default backbone)
  mnv3_tcn   MobileNetV3-Small + causal TCN over the last 15 pictures (same TCN as devtools/sim_games/arch_bench.py)
  effnet_lstm EfficientNet-B0 + LSTM (the registry's efficientnet_lstm idea)

Every network also gets the mission kind (farm / fight / travel) as a small learned vector: the same picture asks for a
different action in a different mission. ``EventNet`` (MobileNetV3 + causal TCN) recognises world events (wind-up,
hit taken, monster down, herb taken, flag reached) from the pictures alone. All start from zero (no downloads) and
can play in streaming mode: each new picture goes through the picture network once.
"""

from __future__ import annotations

from collections import deque

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .spec import KINDS
from .world import ACTIONS, EVENTS

ARCHS = ("mnv3", "mnv3_tcn", "effnet_lstm")
SIZE = (96, 96)


def backbone(kind: str, grid: int = 1):
    """grid=1: the usual average over the whole picture (loses WHERE things are); grid=3: keep a 3 x 3 map of the
    picture, so the network still knows what is left, right, above and below (needed to walk somewhere)."""
    import torchvision

    if kind.startswith("mnv3"):
        m, nf = torchvision.models.mobilenet_v3_small(weights=None), 576
    else:
        m, nf = torchvision.models.efficientnet_b0(weights=None), 1280
    return nn.Sequential(
        m.features, nn.AdaptiveAvgPool2d(grid), nn.Flatten()
    ), nf * grid * grid


class CausalTCN(nn.Module):
    """Kernel 3, dilations 1-2-4, residual: each output sees itself and the 14 pictures before it, never the future."""

    def __init__(self, ch: int = 128):
        super().__init__()
        self.dil = (1, 2, 4)
        self.convs = nn.ModuleList(nn.Conv1d(ch, ch, 3, dilation=d) for d in self.dil)
        self.view = 1 + 2 * sum(self.dil)

    def forward(self, x):  # (B, T, C)
        y = x.transpose(1, 2)
        for d, conv in zip(self.dil, self.convs):
            y = y + F.relu(conv(F.pad(y, (2 * d, 0))))
        return y.transpose(1, 2)


def to_input(frames: np.ndarray, size=SIZE) -> torch.Tensor:
    """uint8 (..., H, W, 3) -> float (..., 3, *size) in 0-1 (sharp, nearest-neighbour scaling)."""
    x = torch.as_tensor(np.ascontiguousarray(frames)).float().div_(255)
    lead = x.shape[:-3]
    x = x.reshape(-1, *x.shape[-3:]).permute(0, 3, 1, 2)
    x = F.interpolate(x, size=tuple(size), mode="nearest")
    return x.reshape(*lead, 3, *size)


class _Base(nn.Module):
    def __init__(
        self, arch: str, outputs: int, with_kind: bool, size=SIZE, grid: int = 1
    ):
        super().__init__()
        self.size, self.grid = tuple(size), grid
        if arch not in ARCHS:
            raise ValueError(f"arch must be one of {ARCHS}")
        self.arch, self.with_kind = arch, with_kind
        self.backbone, nf = backbone(arch, grid)
        self.proj = nn.Sequential(nn.Linear(nf, 128), nn.ReLU())
        self.kind_vec = nn.Embedding(len(KINDS), 128) if with_kind else None
        self.time = CausalTCN() if arch == "mnv3_tcn" else nn.LSTM(128, 128, batch_first=True) if arch == "effnet_lstm" else None  # fmt: skip
        self.head = nn.Linear(128, outputs)
        self.reset_stream()

    def _temporal(self, f):
        if self.time is None:
            return f
        return self.time(f) if isinstance(self.time, CausalTCN) else self.time(f)[0]

    def forward(self, clips, kinds=None):  # clips (B, T, 3, H, W), kinds (B,) long
        b, t = clips.shape[:2]
        f = self.proj(self.backbone(clips.flatten(0, 1))).view(b, t, -1)
        if self.kind_vec is not None:
            f = f + self.kind_vec(kinds)[:, None, :]
        return self.head(self._temporal(f))

    # streaming play: one new picture per decision
    def reset_stream(self):
        self._cache, self._h = deque(maxlen=15), None

    def stream(self, frame: np.ndarray, kind: str = "farm") -> torch.Tensor:
        x = to_input(frame[None], self.size)
        f = self.proj(self.backbone(x))
        if self.kind_vec is not None:
            f = f + self.kind_vec(torch.tensor([KINDS.index(kind)]))
        if self.time is None:
            return self.head(f)[0]
        if isinstance(self.time, CausalTCN):
            self._cache.append(f[0])
            seq = torch.stack(list(self._cache))[None]
            return self.head(self.time(seq))[0, -1]
        out, self._h = self.time(f[:, None, :], self._h)
        return self.head(out)[0, -1]


class PlayNet(_Base):
    def __init__(self, arch: str, size=SIZE, grid: int = 1):
        super().__init__(arch, len(ACTIONS), with_kind=True, size=size, grid=grid)


class EventNet(_Base):
    """MobileNetV3 + causal TCN, one yes/no answer per event (an event can need the pictures before it)."""

    def __init__(self, arch: str = "mnv3_tcn", size=SIZE, grid: int = 1):
        super().__init__(arch, len(EVENTS), with_kind=False, size=size, grid=grid)
