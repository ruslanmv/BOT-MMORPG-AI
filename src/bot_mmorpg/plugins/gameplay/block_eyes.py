"""Learned "eyes" for 3D block worlds: one game picture in, a 32 x 18 map out (what is there, how many blocks away).

The network of the Luanti wood player (docs/luanti-wood-task.md). This file only rebuilds and uses it, so the app can
load a downloaded package; training lives in ``devtools/luanti_wood/eyes.py``. Reuse guide: docs/learned-eyes-guide.md.
"""

from __future__ import annotations

from typing import Any, Dict, List

ARCHITECTURE = "luanti_wood_eyes"
WIDTH, HEIGHT, COLS, ROWS = 256, 144, 32, 18
KINDS = ["sky", "solid", "leaves", "trunk", "water"]


def build_model():
    """The same layers and names as the trained network, with empty weights (nothing is downloaded)."""
    import torch
    import torch.nn.functional as F
    from torch import nn
    from torchvision.models import mobilenet_v3_small

    def mix(n):
        return nn.Sequential(
            nn.Conv2d(n, n, 3, 1, 1, groups=n, bias=False), nn.BatchNorm2d(n), nn.Hardswish(),
            nn.Conv2d(n, n, 1, bias=False), nn.BatchNorm2d(n), nn.Hardswish())  # fmt: skip

    class Eyes(nn.Module):
        def __init__(self, ch=64):
            super().__init__()
            f = mobilenet_v3_small(weights=None).features
            self.s4, self.s8, self.s16, self.s32 = f[:2], f[2:4], f[4:9], f[9:12]
            self.l4 = nn.Sequential(nn.Conv2d(16, 32, 3, 2, 1, bias=False), nn.BatchNorm2d(32), nn.Hardswish(), nn.Conv2d(32, ch, 1))  # fmt: skip
            self.l8 = nn.Conv2d(24, ch, 1)
            self.l16 = nn.Conv2d(48, ch, 1)
            self.l32 = nn.Conv2d(96, ch, 1)
            self.m16, self.m8a, self.m8b = mix(ch), mix(ch), mix(ch)
            self.head = nn.Conv2d(ch, len(KINDS) + 1, 1)
            self.register_buffer("mean", torch.zeros(1, 3, 1, 1))
            self.register_buffer("std", torch.ones(1, 3, 1, 1))

        def forward(self, x):
            """RGB in 0..255 (N, 3, 144, 256) -> kind scores (N, 5, 18, 32), log2 of the distance (N, 18, 32)."""
            c4 = self.s4((x.float() / 255.0 - self.mean) / self.std)
            c8 = self.s8(c4)
            c16 = self.s16(c8)

            def up(t, like):
                return F.interpolate(t, size=like.shape[-2:], mode="bilinear", align_corners=False)  # fmt: skip

            p16 = self.m16(self.l16(c16) + up(self.l32(self.s32(c16)), c16))
            p8 = self.l8(c8) + self.l4(c4) + up(p16, c8)
            o = self.head(self.m8b(self.m8a(p8)))
            return o[:, :-1], o[:, -1]

    return Eyes()


def look_ahead(model, rgb) -> List[Dict[str, Any]]:
    """What is in the middle of one picture (RGB uint8, any size), most likely first."""
    import numpy as np
    import torch
    from PIL import Image

    small = np.array(Image.fromarray(rgb).resize((WIDTH, HEIGHT), Image.BILINEAR))
    with torch.no_grad():
        s, _d = model(torch.from_numpy(small).permute(2, 0, 1)[None])
    mid = torch.softmax(s[0], 0)[:, ROWS // 2 - 1 : ROWS // 2 + 1, COLS // 2 - 1 : COLS // 2 + 1]  # fmt: skip
    p = mid.mean((1, 2)).tolist()
    return sorted(({"label": k, "p": round(v, 4)} for k, v in zip(KINDS, p)), key=lambda r: -r["p"])  # fmt: skip
