"""Experimental causal Xonotic detector. No game state, recording or input device access.

Inputs: RGB in [-1, 1], previous recurrent state, and elapsed seconds + previous
commanded camera rates. Use one explicit state per match. No pretrained weights.
"""

from typing import NamedTuple, Optional

import torch
from torch import Tensor, nn
from torch.nn import functional as F


class Prediction(NamedTuple):
    screen: Tensor  # [N, 4], live / dead / overlay / other (overlay takes priority)
    team: Tensor  # [N, 3], red / blue / unknown
    local: Tensor  # [N, 7, 45, 80], current image evidence
    fused: Tensor  # same layout with causal context
    memory: Tensor  # [N, 32, 12, 20]


def block(cin: int, cout: int, stride: int = 1) -> nn.Module:
    return nn.Sequential(
        nn.Conv2d(cin, cout, 3, stride, 1, bias=False),
        nn.GroupNorm(8, cout),
        nn.SiLU(),
    )


class SpatialMemory(nn.Module):
    """A ConvGRU at 1/16 resolution, conditioned on the previous motor command."""

    def __init__(self):
        super().__init__()
        self.gates = nn.Conv2d(32 + 32 + 3, 64, 3, padding=1)
        self.propose = nn.Conv2d(32 + 32 + 3, 32, 3, padding=1)

    def forward(self, x: Tensor, last: Optional[Tensor], motion: Tensor) -> Tensor:
        if last is None:
            last = torch.zeros_like(x)
        command = motion[:, :, None, None].expand(-1, -1, x.size(2), x.size(3))
        context = torch.cat((x, command), dim=1)
        gates = self.gates(torch.cat((context, last), dim=1))
        reset, update = gates.sigmoid().chunk(2, dim=1)
        candidate = self.propose(torch.cat((context, reset * last), dim=1)).tanh()
        return last + update * (candidate - last)


class ArenaVision(nn.Module):
    """Each dense head predicts center logit, red/blue logits, dx, dy, width, height."""

    def __init__(self):
        super().__init__()
        self.detail = nn.Sequential(block(3, 24, 2), block(24, 32, 2))
        self.middle = nn.Sequential(block(32, 48, 2), block(48, 48))
        self.context = nn.Sequential(block(48, 80, 2), block(80, 80))
        self.screen = nn.Sequential(
            nn.AdaptiveAvgPool2d((3, 5)), nn.Flatten(), nn.Linear(80 * 15, 7)
        )
        self.reduce = nn.Conv2d(80, 32, 1)
        self.recurrent = SpatialMemory()
        self.combine = block(48 + 32, 32)
        self.shallow = nn.Conv2d(32, 16, 1)
        self.local = nn.Sequential(block(16 + 32, 32), nn.Conv2d(32, 7, 1))
        self.residual = nn.Sequential(block(32 + 32, 32), nn.Conv2d(32, 7, 1))

    def layers(self, rgb: Tensor):
        """What it sees at 1/4, 1/8 and 1/16 of the picture."""
        fine = self.detail(rgb)
        mid = self.middle(fine)
        return fine, mid, self.context(mid)

    def forward(
        self,
        rgb: Tensor,
        motion: Tensor,
        previous: Optional[Tensor] = None,
        *,
        temporal: bool = True,
    ) -> Prediction:
        """Motion columns are dt / 0.1 s, previous yaw / 220 and pitch / 220."""
        fine, mid, coarse = self.layers(rgb)
        status = self.screen(coarse)
        compressed = self.reduce(coarse)
        up = F.interpolate(compressed, size=mid.shape[-2:], mode="nearest")
        spatial = self.combine(torch.cat((mid, up), dim=1))
        high = F.interpolate(spatial, size=fine.shape[-2:], mode="nearest")
        local = self.local(torch.cat((self.shallow(fine), high), dim=1))
        if not temporal:
            return Prediction(
                status[:, :4], status[:, 4:], local, local, torch.zeros_like(compressed)
            )
        state = self.recurrent(compressed, previous, motion)
        low = F.interpolate(state, size=mid.shape[-2:], mode="nearest")
        residual = self.residual(torch.cat((spatial, low), dim=1))
        fused = local + F.interpolate(
            residual, size=fine.shape[-2:], mode="bilinear", align_corners=False
        )
        return Prediction(status[:, :4], status[:, 4:], local, fused, state)


class KnowingVision(ArenaVision):
    """Player D: the same outputs, but the first layers already know everyday pictures (EfficientNet-B0, ImageNet).
    `big`: it looks at the picture at twice the size, one step deeper, for the same squares: small fighters keep more."""

    def __init__(self, pretrained: bool = False, big: bool = False):
        super().__init__()
        from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0
        from torchvision.ops.misc import FrozenBatchNorm2d

        weights = EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
        f = efficientnet_b0(weights=weights).features
        for parent in list(
            f.modules()
        ):  # small batches would spoil what it knows about brightness
            for name, child in list(parent.named_children()):
                if isinstance(child, nn.BatchNorm2d):
                    frozen = FrozenBatchNorm2d(child.num_features, eps=child.eps)
                    own = {
                        k: v
                        for k, v in child.state_dict().items()
                        if k != "num_batches_tracked"
                    }
                    frozen.load_state_dict(own)
                    setattr(parent, name, frozen)
        # 1/4, 1/8 and 1/16 of the picture
        parts, wide = (
            ([f[:4], f[4:6], f[6:8]], (40, 112, 320))
            if big
            else ([f[:3], f[3:4], f[4:6]], (24, 40, 112))
        )
        self.known = nn.ModuleList(parts)
        self.detail, self.middle, self.context = (
            block(wide[0], 32),
            block(wide[1], 48),
            block(wide[2], 80),
        )
        self.register_buffer("size", torch.tensor(2.0 if big else 1.0))
        self.big = big
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406])[:, None, None])
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225])[:, None, None])

    def layers(self, rgb: Tensor):
        if self.big:
            rgb = F.interpolate(
                rgb, scale_factor=2, mode="bilinear", align_corners=False
            )
        a = self.known[0]((rgb * 0.5 + 0.5 - self.mean) / self.std)
        b = self.known[1](a)
        return self.detail(a), self.middle(b), self.context(self.known[2](b))


def load_eyes(state: dict) -> ArenaVision:
    """The right network for these weights."""
    net = (
        KnowingVision(big=round(float(state.get("size", 1))) == 2)
        if any(k.startswith("known.") for k in state)
        else ArenaVision()
    )
    if isinstance(net, KnowingVision):  # weights from before there were two sizes
        state = {"size": torch.tensor(1.0), **state}
    net.load_state_dict(state)
    return net
