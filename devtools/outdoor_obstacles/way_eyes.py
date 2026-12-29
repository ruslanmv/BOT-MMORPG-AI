"""A small network that says from one picture: is the way left ahead, ahead, right ahead open? Trained on tries.py's labels (RULE.md).

    python devtools/outdoor_obstacles/way_eyes.py train --data <walks> --train 61001-61040,61101-61140 --choose 61041-61050 --out <folder>
    python devtools/outdoor_obstacles/way_eyes.py join --weights <a>.pt <b>.pt --data <walks> --choose 61041-61050 --out <folder>/way_eyes.pt
    python devtools/outdoor_obstacles/way_eyes.py test --weights <folder>/way_eyes.pt --data <test walks> --worlds 62001-62012 --out result.json

Every picture teaches only the one way that was walked; nothing is said about the other two. ``join`` puts one or more networks
into one file: their answers are averaged, each also looks at the mirrored picture. The limit ("not open from here on") comes from the choosing worlds. The test runs once: it refuses when its result is already there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import read  # noqa: E402

W, H = 256, 144  # or wider, --wide: 320 x 180
WAYS = (-45, 0, 45)
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
FALSE_ALARMS = 0.07  # aimed at on the choosing worlds; the rule allows 0.10 (0.08 from ten worlds became 0.115 in the first test)


class WayEyes(nn.Module):
    """MobileNetV3-Small, and a head that still knows where in the picture something is."""

    def __init__(self, pretrained: bool = False, drop: float = 0.4, wide: int = W):
        super().__init__()
        self.wide = wide
        cells = -(-wide * 9 // 16 // 32) * -(-wide // 32)
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

        w = MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        self.body = mobilenet_v3_small(weights=w).features[:12]
        self.head = nn.Sequential(
            nn.Conv2d(96, 24, 1), nn.BatchNorm2d(24), nn.Hardswish(), nn.Flatten(), nn.Dropout(drop),
            nn.Linear(24 * cells, 64), nn.Hardswish(), nn.Dropout(drop), nn.Linear(64, len(WAYS)))  # fmt: skip
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

    def forward(self, x):
        """uint8 RGB (N, 3, 144, 256) -> how much each way looks NOT open (N, 3), before the sigmoid."""
        return self.head(self.body((x.float() / 255 - self.mean) / self.std))


def folders(data, worlds: str) -> list:
    out = []
    for part in worlds.split(","):
        lo, hi = map(int, (part + "-" + part).split("-")[:2])
        out += [Path(data) / str(k) for k in range(lo, hi + 1)]
    missing = [f.name for f in out if not (f / "done.json").exists()]
    if missing:
        raise SystemExit(
            f"not recorded completely: {missing}"
        )  # once a training started with 43 of 60 worlds
    return [f for f in out if (f / "tries.jsonl").exists()]


def pictures(data, worlds: str, wide: int = W):
    rows = read(folders(data, worlds))
    high = wide * 9 // 16
    x = np.zeros((len(rows), 3, high, wide), np.uint8)
    for i, r in enumerate(rows):
        im = cv2.resize(
            cv2.imread(r["path"]), (wide, high), interpolation=cv2.INTER_AREA
        )
        x[i] = im[..., ::-1].transpose(2, 0, 1)
    way = np.array([WAYS.index(r["rel"]) for r in rows])
    shut = np.array([r["label"] != "open" for r in rows], np.float32)
    return torch.from_numpy(x), torch.from_numpy(way), torch.from_numpy(shut), rows


def varied(x, way, g):
    """Mirrored (then left is right), brighter, darker, other colours, a little closer. Never moved sideways: ahead must stay ahead."""
    n = len(x)
    x, way = x.float(), way.clone()
    m = torch.rand(n, generator=g) < 0.5
    x[m] = x[m].flip(3)
    way[m] = len(WAYS) - 1 - way[m]
    x = x * (0.6 + 0.8 * torch.rand(n, 1, 1, 1, generator=g))
    x = x * (0.85 + 0.3 * torch.rand(n, 3, 1, 1, generator=g))
    grey = x.mean(1, keepdim=True)
    s = torch.rand(n, 1, 1, 1, generator=g) * 1.2
    x = grey + (x - grey) * s
    if torch.rand(1, generator=g) < 0.5:
        k = float(torch.rand(1, generator=g)) * 0.12
        high, wide = x.shape[2:]
        a, b = int(high * k / 2), int(wide * k / 2)
        x = nn.functional.interpolate(x[:, :, a : high - a, b : wide - b], (high, wide), mode="bilinear", align_corners=False)  # fmt: skip
    return x.clamp(0, 255), way


@torch.no_grad()
def judge(model, x, way) -> np.ndarray:
    model.eval()
    out = torch.cat([torch.sigmoid(model(x[i : i + 64])) for i in range(0, len(x), 64)])
    return out[torch.arange(len(x)), way].numpy()


def limit_for(p, shut, alarms: float = FALSE_ALARMS) -> float:
    return float(np.quantile(p[shut == 0], 1 - alarms))


def numbers(p, shut, limit: float, digits: int = 3) -> dict:
    """Rounded for reading. A rule is checked with ``digits=15``: 69.97 % is not 70 %."""
    said = p > limit
    a, b = shut == 1, shut == 0
    pairs = p[a][:, None] - p[b][None]
    auc = (float((pairs > 0).sum()) + 0.5 * float((pairs == 0).sum())) / max(
        1, pairs.size
    )
    return {
        "pictures": len(p),
        "not_open": int(a.sum()),
        "not_open_found": round(float(said[a].mean()), digits) if a.any() else None,
        "open_called_not_open": round(float(said[b].mean()), digits) if b.any() else None,
        "right": round(float((said == a).mean()), digits),
        "always_open_right": round(float(b.mean()), digits),
        "auc": round(float(auc), digits),
    }


def train(a) -> None:
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    x, way, shut, _ = pictures(a.data, a.train, a.wide)
    cx, cw, cs, _ = pictures(a.data, a.choose, a.wide)
    print(json.dumps({"train": len(x), "not_open": int(shut.sum()), "choose": len(cx), "choose_not_open": int(cs.sum())}), flush=True)  # fmt: skip
    m = WayEyes(pretrained=True, drop=a.drop, wide=a.wide)
    if a.body:  # a picture network that already learned from something else (open_datasets/school.py)
        m.body.load_state_dict(torch.load(a.body, map_location="cpu", weights_only=True)["body"])  # fmt: skip
    groups = [{"params": m.body.parameters(), "lr": a.lr / 5}, {"params": m.head.parameters(), "lr": a.lr}]  # fmt: skip
    steps = a.epochs * (len(x) // a.batch)
    opt = torch.optim.AdamW(groups, weight_decay=0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [a.lr / 5, a.lr], total_steps=steps)
    # the answer of somebody who never sees the picture: how often each way was not open in training
    blind = [
        float(shut[way == k].mean()) if (way == k).any() else 0.0
        for k in range(len(WAYS))
    ]
    heavy = float((shut == 0).sum() / max(1, shut.sum()))
    best, out = -1.0, Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for e in range(a.epochs):
        m.train()
        t, order, total = time.time(), torch.randperm(len(x), generator=g), 0.0
        for i in range(len(x) // a.batch):
            k = order[i * a.batch : (i + 1) * a.batch]
            xx, ww = varied(x[k], way[k], g)
            s = m(xx)[torch.arange(len(k)), ww]
            y = shut[k] * 0.9 + 0.05  # a label from walking can be wrong
            loss = nn.functional.binary_cross_entropy_with_logits(s, y, weight=1 + shut[k] * (heavy - 1))  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            total += loss.item()
        p = judge(m, cx, cw)
        limit = limit_for(p, cs.numpy())
        n = numbers(p, cs.numpy(), limit)
        print(json.dumps({"epoch": e, "loss": round(total / (len(x) // a.batch), 3), **n, "s": round(time.time() - t)}), flush=True)  # fmt: skip
        if n["auc"] > best:
            best = n["auc"]
            torch.save({"state": m.state_dict(), "limit": limit, "choose": n, "blind": blind, "settings": vars(a) | {"what": None}}, out / "way_eyes.pt")  # fmt: skip


def load(weights):
    """One network, or several joined: (networks, limit, how often each way was not open in training)."""
    d = torch.load(weights, map_location="cpu", weights_only=True)
    out = []
    for one in d.get("joined") or [d]:
        m = WayEyes(wide=one["settings"].get("wide", W))
        m.load_state_dict(one["state"])
        out.append(m.eval())
    return out, d["limit"], d["blind"]


def together(models, x, way) -> np.ndarray:
    """The mean of all networks, each looking at the picture and at its mirror image."""
    out = []
    for m in models:
        size = (m.wide * 9 // 16, m.wide)
        y = x if x.shape[2:] == size else nn.functional.interpolate(x.float(), size, mode="area")  # fmt: skip
        out += [judge(m, y, way), judge(m, y.flip(3), len(WAYS) - 1 - way)]
    return np.mean(out, 0)


def join(a) -> None:
    parts = [torch.load(w, map_location="cpu", weights_only=True) for w in a.weights]
    wide = max(p["settings"].get("wide", W) for p in parts)
    x, way, shut, _ = pictures(a.data, a.choose, wide)
    p = together([load(w)[0][0] for w in a.weights], x, way)
    limit = limit_for(p, shut.numpy())
    n = numbers(p, shut.numpy(), limit)
    keep = [{"state": q["state"], "settings": q["settings"]} for q in parts]
    torch.save({"joined": keep, "limit": limit, "choose": n, "blind": parts[0]["blind"]}, a.out)  # fmt: skip
    print(json.dumps({"networks": len(parts), "limit": round(limit, 3), **n}))


def split(p, shut, limit: float, key) -> dict:
    return {str(k): numbers(p[key == k], shut[key == k], limit) for k in np.unique(key)}  # fmt: skip


def test(a) -> None:
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    models, limit, blind = load(a.weights)
    x, way, shut, rows = pictures(a.data, a.worlds, max(m.wide for m in models))
    p, s = together(models, x, way), shut.numpy()
    n, exact = numbers(p, s, limit), numbers(p, s, limit, digits=15)
    world = np.array([Path(r["path"]).parent.name for r in rows])
    passed = {
        "not_open_found >= 0.70": exact["not_open_found"] >= 0.70,
        "open_called_not_open <= 0.10": exact["open_called_not_open"] <= 0.10,
        "better than always open": exact["right"] > exact["always_open_right"],
    }
    r = {"all": n, "auc_without_the_picture": numbers(np.array(blind)[way.numpy()], s, 1.0)["auc"], "limit": limit, "rules": passed, "counts": n["not_open"] >= 150, "PASS": all(passed.values()) and n["not_open"] >= 150,
         "worlds": split(p, s, limit, world), "ways": split(p, s, limit, np.array([r["rel"] for r in rows])), "labels": split(p, s, limit, np.array([r["label"] for r in rows])),
         "weights_sha256": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest()}  # fmt: skip
    out.write_text(json.dumps(r, indent=1))
    print(
        json.dumps(
            {
                k: r[k]
                for k in ("all", "auc_without_the_picture", "rules", "counts", "PASS")
            },
            indent=1,
        )
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", required=True)
    t.add_argument("--train", required=True)
    t.add_argument("--choose", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--epochs", type=int, default=14)
    t.add_argument("--batch", type=int, default=32)
    t.add_argument("--lr", type=float, default=2e-3)
    t.add_argument("--drop", type=float, default=0.4)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--wide", type=int, default=W)
    t.add_argument("--body", help="start from this picture network (open_datasets/school.py) instead of ImageNet alone")
    j = sub.add_parser("join")
    j.add_argument("--weights", nargs="+", required=True)
    j.add_argument("--data", required=True)
    j.add_argument("--choose", required=True)
    j.add_argument("--out", required=True)
    s = sub.add_parser("test")
    s.add_argument("--weights", required=True)
    s.add_argument("--data", required=True)
    s.add_argument("--worlds", required=True)
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    {"train": train, "join": join, "test": test}[a.what](a)


if __name__ == "__main__":
    main()
