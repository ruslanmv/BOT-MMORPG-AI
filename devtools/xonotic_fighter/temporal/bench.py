"""Time synthetic forward passes only. Does not launch Xonotic or load a checkpoint."""

import json
import platform
import statistics
import time

import torch

from .. import eyes
from .vision import ArenaVision


def summary(model, times):
    return {
        "parameters_loaded": sum(p.numel() for p in model.parameters()),
        "median_ms": round(statistics.median(times), 3),
        "p95_ms": round(statistics.quantiles(times, n=100, method="inclusive")[94], 3),
    }


@torch.inference_mode()
def main():
    torch.manual_seed(7)
    torch.set_num_threads(2)
    frames = torch.rand(120, 1, 3, 180, 320) * 2 - 1
    motion = torch.tensor([[1.0, 0.0, 0.0]])
    base, candidate = eyes.make_net().eval(), ArenaVision().eval()
    variants = [
        ("eyes", base, lambda x, _: base(x)),
        (
            "spatial_only",
            candidate,
            lambda x, _: candidate(x, motion, temporal=False).memory,
        ),
        ("temporal", candidate, lambda x, h: candidate(x, motion, h).memory),
    ]
    times = {key: [] for key, _, _ in variants}
    memory = {key: None for key in times}
    for i, frame in enumerate(frames):
        # Rotate order each frame to share variation in CPU load across variants.
        shift = i % len(variants)
        for key, _, forward in variants[shift:] + variants[:shift]:
            start = time.perf_counter_ns()
            memory[key] = forward(frame, memory[key])
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if i >= 20:
                times[key].append(elapsed)
    report = {
        "torch": torch.__version__,
        "machine": platform.machine(),
        "device": "CPU",
        "threads": torch.get_num_threads(),
        "warmup": 20,
        "measured": 100,
        "input": "random 1x3x180x320 float32, seed 7",
        "scope": "untrained forward pass only, no game, capture, decoding or action dispatch",
        "order": "rotate variants each frame",
        **{key: summary(model, times[key]) for key, model, _ in variants},
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
