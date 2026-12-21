"""Kart Pilot: the SuperTuxKart driver model (G02c, docs/stk-runnable-design.md).

Shared by training (devtools/sim_games/stk_pilot.py) and the app's ▶ Play player, so both see exactly the
same inputs:

* the 3D view, the last :data:`FRAMES` pictures (224x126), through a frozen pretrained MobileNetV3-Small encoder;
* a 64x64 **minimap**: the track drawn top-down around the kart, heading up, as the game's on-screen minimap shows
  a player. pystk2 renders no HUD, so it is drawn here from the track's centre line, width and the kart's position.
  No hidden numbers (distance to the centre, next waypoint) go into the model.

Output: steering in :data:`STEER_BINS`. Speed follows one shared rule for every driver (:func:`speed_rule`).
Weights load with ``torch.load(weights_only=True)`` after a sha256 check.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

FRAMES = 4
VIEW_W, VIEW_H = 224, 126
MAP = 64  # minimap size in pixels
MAP_METRES = 96.0  # the minimap shows 96 m x 96 m
KART_AT = (
    MAP // 2,
    int(MAP * 0.72),
)  # the kart sits low in the middle, so more road ahead shows
STEER_BINS = [-1.0, -0.6, -0.25, 0.0, 0.25, 0.6, 1.0]
SPEED_TARGET = 15.0  # m/s, the shared G02b speed rule


def speed_rule(speed: float) -> Tuple[float, bool]:
    """(acceleration, brake): the same for every driver, so only steering differs."""
    return (1.0 if speed < SPEED_TARGET else 0.0), speed > SPEED_TARGET + 4


def steer_bin(steer: float) -> int:
    return min(range(len(STEER_BINS)), key=lambda i: abs(STEER_BINS[i] - steer))


def minimap(
    nodes: Sequence, widths: Sequence, loc: Sequence[float], front: Sequence[float]
):
    """64x64 RGB minimap (numpy uint8): road grey on dark green, kart heading up at KART_AT.

    ``nodes`` are the track's centre-line segments ((x,y,z), (x,y,z)); ``widths`` their road widths (m).
    Only the x/z plane is used (top-down).
    """
    import numpy as np
    from PIL import Image, ImageDraw

    fx, fz = front[0] - loc[0], front[2] - loc[2]
    n = math.hypot(fx, fz) or 1.0
    fx, fz = fx / n, fz / n  # heading (forward) on the ground
    rx, rz = fz, -fx  # right-hand side, so the picture is not mirrored
    s = MAP / MAP_METRES  # pixels per metre

    def to_px(p):
        dx, dz = p[0] - loc[0], p[2] - loc[2]
        return (
            KART_AT[0] + s * (dx * rx + dz * rz),
            KART_AT[1] - s * (dx * fx + dz * fz),
        )

    img = Image.new("RGB", (MAP, MAP), (18, 40, 24))
    d = ImageDraw.Draw(img)
    reach = MAP_METRES * 0.9
    for (a, b), w in zip(nodes, widths):
        wv = float(w[0] if hasattr(w, "__len__") else w)
        if (
            min(
                math.hypot(a[0] - loc[0], a[2] - loc[2]),
                math.hypot(b[0] - loc[0], b[2] - loc[2]),
            )
            > reach
        ):
            continue
        pa, pb = to_px(a), to_px(b)
        d.line([pa, pb], fill=(150, 150, 150), width=max(2, int(round(wv * s))))
    for a, b in nodes:  # centre line on top, so the direction is clear
        if math.hypot(a[0] - loc[0], a[2] - loc[2]) <= reach:
            d.line([to_px(a), to_px(b)], fill=(235, 235, 235), width=1)
    kx, ky = KART_AT
    d.polygon([(kx, ky - 4), (kx - 3, ky + 3), (kx + 3, ky + 3)], fill=(255, 210, 0))
    return np.asarray(img, dtype=np.uint8)


class FrameBuffer:
    """The last FRAMES 3D pictures (the first picture is repeated until the buffer is full)."""

    def __init__(self, n: int = FRAMES) -> None:
        self.n = n
        self.frames: Deque[Any] = deque(maxlen=n)

    def push(self, frame) -> List[Any]:
        if not self.frames:
            for _ in range(self.n - 1):
                self.frames.append(frame)
        self.frames.append(frame)
        return list(self.frames)


def build_model(pretrained: bool = False):
    """KartPilot nn.Module: frozen MobileNetV3-Small on each 3D frame + tiny minimap CNN + GRU head."""
    import torch
    from torch import nn

    class KartPilot(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            from torchvision.models import (
                MobileNet_V3_Small_Weights,
                mobilenet_v3_small,
            )

            enc = mobilenet_v3_small(
                weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None
            )
            self.encoder = nn.Sequential(
                enc.features, nn.AdaptiveAvgPool2d(1), nn.Flatten()
            )  # 576 features
            for p in self.encoder.parameters():
                p.requires_grad = False
            self.register_buffer(
                "mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
            )
            self.register_buffer(
                "std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
            )
            self.view_proj = nn.Sequential(nn.Linear(576, 128), nn.ReLU())
            self.gru = nn.GRU(128, 128, batch_first=True)
            self.map_cnn = nn.Sequential(
                nn.Conv2d(3, 16, 5, stride=2, padding=2), nn.ReLU(),
                nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(32, 32, 3, stride=2, padding=1), nn.ReLU(),
                nn.AdaptiveAvgPool2d(4), nn.Flatten(), nn.Linear(32 * 16, 128), nn.ReLU(),
            )  # fmt: skip
            self.head = nn.Sequential(
                nn.Linear(256, 128),
                nn.ReLU(),
                nn.Dropout(0.1),
                nn.Linear(128, len(STEER_BINS)),
            )

        def features(self, views):  # views: (B, T, 3, H, W) in 0..1 -> (B, T, 576)
            b, t = views.shape[:2]
            x = (views.flatten(0, 1) - self.mean) / self.std
            with torch.no_grad():
                f = self.encoder(x)
            return f.view(b, t, -1)

        def forward_features(
            self, feats, maps
        ):  # feats (B,T,576) cached; maps (B,3,64,64) in 0..1
            _, h = self.gru(self.view_proj(feats))
            return self.head(torch.cat([h[-1], self.map_cnn(maps)], 1))

        def forward(self, views, maps):
            return self.forward_features(self.features(views), maps)

    return KartPilot()


def to_tensors(frames: Sequence, mmap):
    """Frames (HxWx3 uint8, any size) + minimap (64x64x3 uint8) -> model tensors with a batch of 1."""
    import numpy as np
    import torch
    from PIL import Image

    v = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(f)).convert("RGB").resize((VIEW_W, VIEW_H)))
                  for f in frames])  # fmt: skip
    views = torch.from_numpy(v).permute(0, 3, 1, 2).float().div(255)[None]
    maps = (
        torch.from_numpy(np.ascontiguousarray(mmap))
        .permute(2, 0, 1)
        .float()
        .div(255)[None]
    )
    return views, maps


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def save(model, folder: Path, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    import torch

    folder.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), folder / "model.pth")
    man = {"schema": "kart-pilot.v1", "weights_file": "model.pth", "weights_sha256": sha256(folder / "model.pth"),
           "steer_bins": STEER_BINS, "frames": FRAMES, "view": [VIEW_H, VIEW_W], "minimap": MAP,
           "minimap_metres": MAP_METRES, "speed_target": SPEED_TARGET, **(extra or {})}  # fmt: skip
    (folder / "pilot_manifest.json").write_text(json.dumps(man, indent=1))
    return man


def load(folder: Path):
    """Rebuild the pilot from a folder: hash-checked, weights_only (no pickled code runs).

    A store package (``student_manifest.json``, architecture ``kart_pilot``) loads through the shared
    ``export.load_bundle``; a training folder (``pilot_manifest.json``) loads here."""
    import torch

    if (Path(folder) / "student_manifest.json").is_file():
        from ..ai_training import export as ex

        return ex.load_bundle(Path(folder))
    man = json.loads((Path(folder) / "pilot_manifest.json").read_text(encoding="utf-8"))
    w = Path(folder) / man["weights_file"]
    if w.name != "model.pth" or sha256(w) != man["weights_sha256"]:
        raise ValueError("kart pilot weights hash mismatch")
    model = build_model(pretrained=False)
    model.load_state_dict(torch.load(w, map_location="cpu", weights_only=True))
    model.eval()
    return model, man
