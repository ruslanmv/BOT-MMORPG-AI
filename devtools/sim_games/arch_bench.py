"""AutoTeach Lite architecture benchmark on CarRacing (dev only). Rule: docs/autoteach-lite-bench.md.

Variants: A MobileNetV3-Small single frame; B MobileNetV3-Small + 128 projection + causal TCN;
C MobileNetV3-Small + 128 projection + LSTM; D MobileNetV4-Conv-Small + 128 projection + causal TCN.
All from zero. Temporal variants train on clips of consecutive frames (each frame passes the picture
network once per clip) and play in streaming mode with a feature cache.

    python devtools/sim_games/arch_bench.py train --variant B --seed 1 --out .dev-data/sims/bench/B-s1
    python devtools/sim_games/arch_bench.py drive --model .dev-data/sims/bench/B-s1/model.pt --seeds 200-204
    python devtools/sim_games/arch_bench.py latency --variant B
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

import cr_drive as crd  # noqa: E402
from bot_mmorpg.plugins.gameplay import adapter as gp  # noqa: E402

ROOT = HERE.parents[1]
RUNS = [
    ROOT / ".dev-data/sims/runs/crd-train",
    ROOT / ".dev-data/sims/runs/crd-dagger1",
]
CLASSES = ["hard_left", "left", "straight", "right", "hard_right"]
H, W = 84, 96
CLIP, EPOCHS, BATCH, LR = 16, 8, 8, 1e-3
DECIDE_EVERY = 2  # recorded frames are every 2nd simulator step
VARIANTS = {
    "A": ("mnv3", "single"),
    "B": ("mnv3", "tcn"),
    "C": ("mnv3", "lstm"),
    "D": ("mnv4", "tcn"),
}


# ---------------------------------------------------------------- models
def backbone(kind: str):
    if kind == "mnv3":
        import torchvision

        m = torchvision.models.mobilenet_v3_small(weights=None)
        return nn.Sequential(m.features, nn.AdaptiveAvgPool2d(1), nn.Flatten()), 576
    import timm

    m = timm.create_model("mobilenetv4_conv_small", pretrained=False, num_classes=0)
    with (
        torch.no_grad()
    ):  # timm's num_features (960) is before its 1280-wide head: measure the real size
        nf = m.eval()(torch.zeros(1, 3, H, W)).shape[1]
    return m.train(), nf


class CausalTCN(nn.Module):
    """Kernel 3, dilations 1-2-4, residual: each output sees itself and the 14 frames before it."""

    def __init__(self, ch: int = 128):
        super().__init__()
        self.dil = (1, 2, 4)
        self.convs = nn.ModuleList(nn.Conv1d(ch, ch, 3, dilation=d) for d in self.dil)
        self.view = 1 + 2 * sum(self.dil)

    def forward(self, x):  # x: (B, T, C)
        y = x.transpose(1, 2)
        for d, conv in zip(self.dil, self.convs):
            y = y + F.relu(conv(F.pad(y, (2 * d, 0))))
        return y.transpose(1, 2)


class Player(nn.Module):
    def __init__(self, variant: str):
        super().__init__()
        bb, feat = VARIANTS[variant]
        self.variant, self.kind = variant, feat
        self.backbone, nf = backbone(bb)
        if feat == "single":
            self.head = nn.Linear(nf, len(CLASSES))
        else:
            self.proj = nn.Sequential(nn.Linear(nf, 128), nn.ReLU())
            self.time = (
                CausalTCN() if feat == "tcn" else nn.LSTM(128, 128, batch_first=True)
            )
            self.head = nn.Linear(128, len(CLASSES))

    def features(self, x):  # (N, 3, H, W) -> (N, C)
        f = self.backbone(x)
        return f if self.kind == "single" else self.proj(f)

    def temporal(self, f):  # (B, T, 128) -> (B, T, 128)
        if self.kind == "tcn":
            return self.time(f)
        return self.time(f)[0]

    def forward(self, clips):  # (B, T, 3, H, W) -> (B, T, classes)
        b, t = clips.shape[:2]
        f = self.features(clips.flatten(0, 1)).view(b, t, -1)
        return self.head(f if self.kind == "single" else self.temporal(f))


# ---------------------------------------------------------------- data
def load_data():
    from PIL import Image

    eps = []
    for run in RUNS:
        rows = [json.loads(line) for line in (run / "truth.jsonl").open()]
        by = {}
        for r in rows:
            by.setdefault((run.name, r["episode"]), []).append(r)
        for (_, _), rs in sorted(by.items()):
            imgs = np.stack(
                [np.asarray(Image.open(run / r["frame"]).convert("RGB")) for r in rs]
            )
            labels = np.array([CLASSES.index(r["scene"]) for r in rs], np.int64)
            eps.append((imgs, labels))
    return eps


def clips_for_epoch(eps, rnd):
    out = []
    for e, (imgs, _) in enumerate(eps):
        n = len(imgs)
        start = rnd.randrange(CLIP) if n > CLIP else 0
        out += [(e, s) for s in range(start, max(1, n - CLIP + 1), CLIP)]
    rnd.shuffle(out)
    return out


def to_tensor(a):
    return torch.from_numpy(a).permute(0, 3, 1, 2).float().div(255)


def cmd_train(a) -> dict:
    torch.manual_seed(a.seed)
    rnd = random.Random(a.seed)
    torch.set_num_threads(a.threads)
    eps = load_data()
    model = Player(a.variant)
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    steps_per_epoch = math.ceil(len(clips_for_epoch(eps, random.Random(0))) / BATCH)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(
        opt, T_max=EPOCHS * steps_per_epoch
    )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = []
    t0 = time.time()
    for ep in range(EPOCHS):
        model.train()
        clips, tot, n = clips_for_epoch(eps, rnd), 0.0, 0
        for i in range(0, len(clips), BATCH):
            batch = clips[i : i + BATCH]
            x = torch.stack([to_tensor(eps[e][0][s : s + CLIP]) for e, s in batch])
            y = torch.stack(
                [torch.from_numpy(eps[e][1][s : s + CLIP]) for e, s in batch]
            )
            loss = F.cross_entropy(model(x).flatten(0, 1), y.flatten())
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot, n = tot + float(loss), n + 1
        log.append(
            {
                "epoch": ep + 1,
                "loss": round(tot / n, 4),
                "seconds": round(time.time() - t0),
            }
        )
        print(json.dumps(log[-1]), flush=True)
    torch.save(
        {"variant": a.variant, "seed": a.seed, "state": model.state_dict()},
        out / "model.pt",
    )
    info = {
        "variant": a.variant,
        "seed": a.seed,
        "params": sum(p.numel() for p in model.parameters()),
        "frames": int(sum(len(e[1]) for e in eps)),
        "log": log,
    }
    (out / "train.json").write_text(json.dumps(info, indent=1))
    return info


# ---------------------------------------------------------------- play
class Streamer:
    """Decides every DECIDE_EVERY steps; temporal variants cache earlier frames' features."""

    def __init__(self, model: Player):
        self.m = model.eval()
        self.view = model.time.view if model.kind == "tcn" else 64
        self.cache = deque(maxlen=self.view)
        self.h = None  # LSTM state
        self.steer, self.k = 0.0, 0

    @torch.no_grad()
    def decide(self, image) -> int:
        from PIL import Image

        x = np.asarray(Image.fromarray(np.ascontiguousarray(image)).resize((W, H)))
        f = self.m.features(to_tensor(x.copy()[None]))
        if self.m.kind == "single":
            return int(self.m.head(f)[0].argmax())
        if self.m.kind == "lstm":
            y, self.h = self.m.time(f[None], self.h)
            return int(self.m.head(y[0, -1]).argmax())
        self.cache.append(f[0])
        y = self.m.time(torch.stack(list(self.cache))[None])
        return int(self.m.head(y[0, -1]).argmax())

    def steer_for(self, image) -> float:
        if self.k % DECIDE_EVERY == 0:
            self.steer = crd.STEER_BINS[CLASSES[self.decide(image)]]
        self.k += 1
        return self.steer


def load_model(path: Path) -> Player:
    ck = torch.load(path, map_location="cpu", weights_only=True)
    m = Player(ck["variant"])
    m.load_state_dict(ck["state"])
    return m


def cmd_drive(a) -> dict:
    torch.set_num_threads(a.threads)
    if a.target_kmh:
        crd.TARGET_KMH = (
            a.target_kmh
        )  # speed_rule reads the module constant at call time
    ad = crd.CarRacingAdapter()
    out = Path(a.out or Path(a.model).parent / f"drive-{a.seeds}")
    out.mkdir(parents=True, exist_ok=True)
    model = load_model(Path(a.model))
    results = []
    for seed in crd.parse_seeds(a.seeds):
        s = Streamer(model)

        def pol(obs, s=s):
            return {
                "steer": s.steer_for(obs.image),
                **crd.speed_rule(obs.info["speed"]),
            }

        rec = gp.EventRecorder(out / f"events-{seed}.jsonl")
        r = gp.ControlLoop(ad, pol, "hybrid", rec, max_steps=crd.STEPS + 5).run(
            seed, "drive"
        )
        rec.close()
        row = {"seed": seed, "reason": r["reason"], **r["status"]}
        results.append(row)
        print(json.dumps(row), flush=True)
    ad.env.close()
    n = len(results)
    summary = {
        "model": str(a.model),
        "seeds": a.seeds,
        "tracks": n,
        "mean_progress": round(sum(r["progress"] for r in results) / n, 4),
        "mean_grass_share": round(sum(r["grass_share"] for r in results) / n, 4),
        "results": results,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def cmd_latency(a) -> dict:
    torch.set_num_threads(1)
    torch.manual_seed(0)
    s = Streamer(Player(a.variant))
    img = (np.random.default_rng(0).random((96, 96, 3)) * 255).astype(np.uint8)
    for _ in range(20):
        s.decide(img)
    times = []
    for _ in range(a.n):
        t = time.perf_counter()
        s.decide(img)
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    return {
        "variant": a.variant,
        "median_ms": round(times[len(times) // 2], 2),
        "p90_ms": round(times[int(len(times) * 0.9)], 2),
        "params": sum(p.numel() for p in s.m.parameters()),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    t.add_argument("--seed", type=int, required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--threads", type=int, default=4)
    d = sub.add_parser("drive")
    d.add_argument("--model", required=True)
    d.add_argument("--seeds", required=True)
    d.add_argument("--out")
    d.add_argument("--threads", type=int, default=2)
    d.add_argument(
        "--target-kmh",
        type=float,
        help="speed rule target (default: cr_drive's 30, or CR_TARGET_KMH)",
    )
    lt = sub.add_parser("latency")
    lt.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    lt.add_argument("--n", type=int, default=200)
    a = p.parse_args(argv)
    res = {"train": cmd_train, "drive": cmd_drive, "latency": cmd_latency}[a.cmd](a)
    print(json.dumps({k: v for k, v in res.items() if k not in ("log", "results")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
