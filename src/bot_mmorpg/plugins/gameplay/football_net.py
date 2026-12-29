"""The neural football player's network (Google Research Football, docs/gfootball-neural-task.md).

A small MLP: 125 numbers from the game (the game's own simple115v2 view + 10 held-key flags) -> 19 actions.
Same layers as devtools/gfootball/neural.py ``make_net`` so the frozen weights load unchanged.
"""

from __future__ import annotations

ARCHITECTURE = "gfootball_mlp"
N_IN, N_ACT = 125, 19


def build_model():
    import torch.nn as nn

    return nn.Sequential(
        nn.Linear(N_IN, 256),
        nn.ReLU(),
        nn.Linear(256, 256),
        nn.ReLU(),
        nn.Linear(256, N_ACT),
    )
