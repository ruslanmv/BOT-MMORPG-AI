"""The Luanti wood player's eyes: loads the published weights safely (docs/luanti-wood-task.md).

The same network as devtools/luanti_wood/eyes.py, which is frozen with the final test; tests/test_luanti_eyes.py checks
that both give the same answer. The app can load and check the model; ▶ Play for Luanti is not in the app yet.
"""

from __future__ import annotations

ARCHITECTURE = "luanti_wood_eyes"
KINDS = ["sky", "solid", "leaves", "trunk", "water"]
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


def build_model():
    import torch
    import torch.nn.functional as F
    from torch import nn

    class Eyes(nn.Module):
        def __init__(self, ch=64):
            super().__init__()
            from torchvision.models import mobilenet_v3_small

            f = mobilenet_v3_small(weights=None).features
            self.s4, self.s8, self.s16, self.s32 = (
                f[:2],
                f[2:4],
                f[4:9],
                f[9:12],
            )  # /4, /8, /16, /32
            self.l4 = nn.Sequential(
                nn.Conv2d(16, 32, 3, 2, 1, bias=False),
                nn.BatchNorm2d(32),
                nn.Hardswish(),
                nn.Conv2d(32, ch, 1),
            )
            self.l8, self.l16, self.l32 = (
                nn.Conv2d(24, ch, 1),
                nn.Conv2d(48, ch, 1),
                nn.Conv2d(96, ch, 1),
            )

            def mix(n):
                return nn.Sequential(nn.Conv2d(n, n, 3, 1, 1, groups=n, bias=False), nn.BatchNorm2d(n), nn.Hardswish(),
                                     nn.Conv2d(n, n, 1, bias=False), nn.BatchNorm2d(n), nn.Hardswish())  # fmt: skip

            self.m16, self.m8a, self.m8b = mix(ch), mix(ch), mix(ch)
            self.head = nn.Conv2d(ch, len(KINDS) + 1, 1)
            self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
            self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

        def forward(self, x):
            """x: uint8 or float RGB in 0..255, (N, 3, 144, 256) -> kind scores (N, 5, 18, 32), log2 distance (N, 18, 32)."""
            x = (x.float() / 255.0 - self.mean) / self.std
            c4 = self.s4(x)
            c8 = self.s8(c4)
            c16 = self.s16(c8)
            c32 = self.s32(c16)
            p16 = self.m16(
                self.l16(c16)
                + F.interpolate(
                    self.l32(c32),
                    size=c16.shape[-2:],
                    mode="bilinear",
                    align_corners=False,
                )
            )
            p8 = (
                self.l8(c8)
                + self.l4(c4)
                + F.interpolate(
                    p16, size=c8.shape[-2:], mode="bilinear", align_corners=False
                )
            )
            o = self.head(self.m8b(self.m8a(p8)))
            return o[:, :-1], o[:, -1]

    return Eyes()
