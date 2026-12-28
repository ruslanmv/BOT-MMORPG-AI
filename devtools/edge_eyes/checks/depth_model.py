"""Would a ready-made depth model see edges better? Frozen Depth-Anything-V2-Small (Apache-2.0) with a small trained head, alone and mixed with the edge eyes.
Result 2026-12-28: no (README.md). Kept, because the same question comes back for every new game.

    python devtools/edge_eyes/checks/depth_model.py features --model <folder> --data <pictures> --worlds 66001-66040 --out /dev/shm/train.pt
    python devtools/edge_eyes/checks/depth_model.py features --model <folder> --data <pictures> --worlds 66041-66050 --out /dev/shm/choose.pt
    python devtools/edge_eyes/checks/depth_model.py head --train /dev/shm/train.pt --choose /dev/shm/choose.pt --with edge.pt --data <pictures> --worlds 66041-66050

<folder>: config.json and model.safetensors of huggingface.co/depth-anything/Depth-Anything-V2-Small-hf. ``features`` needs transformers (own environment; used 2026-12-28 with
tokenizers>=0.23.1,<0.24) and 230 KB a picture: keep the files in memory (/dev/shm), not on a full disk. About 25 ms a picture on 4 cores, twice (mirror image).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import edge_net as n  # noqa: E402

SHAPE = (126, 224)  # 9 x 16 patches of 14
MEAN, STD = (torch.tensor(v)[:, None, None] for v in ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)))  # fmt: skip


def features(a) -> None:
    from transformers import DepthAnythingForDepthEstimation

    m = DepthAnythingForDepthEstimation.from_pretrained(a.model, use_kernels=False).eval()  # fmt: skip

    def go(x):
        f, d = [], []
        with torch.no_grad():
            for i in range(0, len(x), 16):
                b = nn.functional.interpolate(x[i : i + 16].float() / 255, SHAPE, mode="area")  # fmt: skip
                maps = m.backbone.forward((b - MEAN) / STD, output_hidden_states=True).feature_maps  # fmt: skip
                depth = m.head(m.neck(maps, 9, 16), 9, 16)
                f.append(maps[-1][:, -144:].half())  # without the class token
                d.append(nn.functional.interpolate(depth[:, None].float(), (36, 64), mode="area")[:, 0].half())  # fmt: skip
        return torch.cat(f), torch.cat(d)

    x, y, far, _ = n.read(a.data, a.worlds)
    (f, d), (fm, dm) = go(x), go(x.flip(3))
    torch.save({"f": f, "d": d, "fm": fm, "dm": dm, "y": torch.from_numpy(y), "far": torch.from_numpy(far)}, a.out)  # fmt: skip
    print(len(x), "pictures")


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Dropout2d(0.2), nn.Conv2d(388, 64, 1), nn.BatchNorm2d(64), nn.GELU(),
            nn.Conv2d(64, 32, 3, padding=1), nn.BatchNorm2d(32), nn.GELU(), nn.Flatten(),
            nn.Dropout(0.4), nn.Linear(32 * 144, 96), nn.GELU(), nn.Dropout(0.4), nn.Linear(96, 3))  # fmt: skip

    def forward(self, f, d):
        f = f.float().permute(0, 2, 1).reshape(len(f), 384, 9, 16) / 3
        d = nn.functional.pixel_unshuffle(torch.log1p(d.float())[:, None], 4)
        return self.net(torch.cat([f, d[:, [0, 5, 10, 15]]], 1))


def fit(t, c, seed: int, epochs: int = 8):
    """The head of the best epoch: (area under the curve, what it says about the choosing pictures)."""
    torch.manual_seed(seed)
    g, m, y = torch.Generator().manual_seed(seed), Head(), t["y"].float()
    rounds, heavy = len(y) // 32, float((y == 0).sum() / (y == 1).sum())
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=0.05)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 1.5e-3, total_steps=epochs * rounds)
    cy, best = c["y"].numpy(), (-1.0, None)
    for _ in range(epochs):
        m.train()
        order = torch.randperm(len(y), generator=g)
        for i in range(rounds):
            k, mirror = order[i * 32 : i * 32 + 32], bool(torch.rand(1, generator=g) < 0.5)  # fmt: skip
            f, d, yy = (t["fm"][k], t["dm"][k], y[k].flip(1)) if mirror else (t["f"][k], t["d"][k], y[k])  # fmt: skip
            keep = (yy >= 0) * (1 + (yy == 1) * (heavy - 1))
            loss = nn.functional.binary_cross_entropy_with_logits(m(f, d), yy.clamp(0) * 0.94 + 0.03, weight=keep)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
        m.eval()
        with torch.no_grad():
            p = ((torch.sigmoid(m(c["f"], c["d"])) + torch.sigmoid(m(c["fm"], c["dm"])).flip(1)) / 2).numpy()  # fmt: skip
        auc = n.numbers(p, cy, c["far"].numpy(), 0.5)["auc"]
        if auc > best[0]:
            best = (auc, p)
    return best


def head(a) -> None:
    t, c = (torch.load(f, mmap=True, weights_only=True) for f in (a.train, a.choose))
    x, y, far, _ = n.read(a.data, a.worlds)
    if not np.array_equal(y, c["y"].numpy()):
        raise SystemExit("--choose was made from other worlds than --worlds")
    eyes = n.judge(n.load(a.eyes)[0], x)
    deep = np.mean([fit(t, c, s)[1] for s in range(3)], 0)
    a, b = (np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6))) for p in (deep, eyes))  # fmt: skip
    for share in (0, 0.3, 0.5, 0.7, 1):
        z = share * a + (1 - share) * b
        print("share of the depth model", share, n.numbers(z, y, far, float(np.quantile(z[y == 0], 1 - n.ALARMS))), flush=True)  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    f, h = sub.add_parser("features"), sub.add_parser("head")
    for name in ("--model", "--data", "--worlds", "--out"):
        f.add_argument(name, required=True)
    for name in ("--train", "--choose", "--data", "--worlds"):
        h.add_argument(name, required=True)
    h.add_argument("--with", dest="eyes", required=True)
    a = ap.parse_args()
    {"features": features, "head": head}[a.what](a)


if __name__ == "__main__":
    main()
