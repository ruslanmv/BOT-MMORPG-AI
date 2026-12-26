"""The Commander network (docs/sc2-commander-design.md, section 3): MLP(scalars) + CNN(planes) -> GRU -> 4 decision
heads + a win-chance value. ~1.5 M parameters; a decision takes a few ms on a CPU. Saved like every model in the app
(state dict + manifest with sha256, loaded with torch.load(weights_only=True))."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import torch
from torch import nn

from decisions import HEADS
from features import PLANE, PLANES, SCALARS

HIDDEN = 256


class Commander(nn.Module):
    def __init__(self, hidden: int = HIDDEN):
        super().__init__()
        self.scalars = nn.Sequential(
            nn.Linear(len(SCALARS), 256), nn.ReLU(), nn.Linear(256, 256), nn.ReLU()
        )
        self.planes = nn.Sequential(
            nn.Conv2d(len(PLANES), 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),  # 16
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),  # 8
            nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(), nn.Flatten(),  # 64*8*8
            nn.Linear(64 * (PLANE // 4) ** 2, 256), nn.ReLU(),
        )  # fmt: skip
        self.gru = nn.GRU(512, hidden, batch_first=True)
        self.heads = nn.ModuleDict({k: nn.Linear(hidden, n) for k, n in HEADS.items()})
        self.value = nn.Linear(hidden, 1)

    def forward(self, scalars, planes, h=None):
        """scalars [B, T, S], planes [B, T, P, 32, 32] -> ({head: logits [B, T, n]}, win logit [B, T], h)."""
        b, t = scalars.shape[:2]
        z = torch.cat(
            [
                self.scalars(scalars),
                self.planes(planes.reshape(b * t, *planes.shape[2:])).reshape(b, t, -1),
            ],
            -1,
        )
        out, h = self.gru(z, h)
        return (
            {k: head(out) for k, head in self.heads.items()},
            self.value(out).squeeze(-1),
            h,
        )


def save(model: Commander, folder: Path, extra: dict) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state_dict": model.state_dict()}, folder / "model.pth")
    man = {"architecture": "sc2_commander", "hidden": HIDDEN, "scalars": list(SCALARS), "planes": list(PLANES),
           "heads": HEADS, "weights_sha256": hashlib.sha256((folder / "model.pth").read_bytes()).hexdigest(), **extra}  # fmt: skip
    (folder / "commander_manifest.json").write_text(json.dumps(man, indent=1))
    return man


def load(folder: Path) -> tuple:
    folder = Path(folder)
    man = json.loads((folder / "commander_manifest.json").read_text())
    raw = (folder / "model.pth").read_bytes()
    if hashlib.sha256(raw).hexdigest() != man["weights_sha256"]:
        raise ValueError("model.pth does not match its manifest")
    if (
        man["scalars"] != list(SCALARS)
        or man["planes"] != list(PLANES)
        or man["heads"] != HEADS
    ):
        raise ValueError(
            "this Commander was made for a different feature or decision set"
        )
    m = Commander(man.get("hidden", HIDDEN))
    m.load_state_dict(
        torch.load(folder / "model.pth", weights_only=True)["model_state_dict"]
    )
    return m.eval(), man
