"""The explorer's two small networks in one safe weights file: its eyes and its legs."""

from __future__ import annotations

ARCHITECTURE = "luanti_maze_explorer"


def build_model():
    from torch import nn

    from .eyes import Eyes
    from .legs import Steer

    class Explorer(nn.Module):
        def __init__(self):
            super().__init__()
            self.eyes, self.legs = Eyes(), Steer()

        def forward(self, x, steps=None):
            """What the eyes say about a picture (the legs also need the metres walked: use ``.legs``)."""
            return self.eyes(x)

    return Explorer()
