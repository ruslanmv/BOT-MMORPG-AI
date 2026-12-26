"""Offline synthetic EfficientNet-LSTM parity and timing probe."""

import argparse
import json
import math
import statistics
import time
from collections import deque

import torch

from bot_mmorpg.scripts.models_pytorch import EfficientNetLSTM, EfficientNetWindow


def check_parity(reference, output):
    """A small logit difference can still flip a decision near the threshold."""
    if not torch.isfinite(reference).all() or not torch.isfinite(output).all():
        raise AssertionError("Non-finite logits")
    torch.testing.assert_close(reference, output, atol=1e-6, rtol=1e-5)
    if not torch.equal(reference.sigmoid() > 0.5, output.sigmoid() > 0.5):
        raise AssertionError("Decoded actions differ at the model's 0.5 threshold")
    return (reference - output).abs().max().item()


def benchmark(device="cpu", frames=32, repeat_run=1):
    torch.manual_seed(17)
    model = EfficientNetLSTM(pretrained=False).to(device).eval()
    streams = {"cached": EfficientNetWindow(model)}
    if device == "cpu":
        streams["exact_repeat"] = EfficientNetWindow(model, reuse_identical=True)
    size = model.temporal_frames
    history = deque(maxlen=size)
    times = {key: [] for key in ["full", *streams]}
    max_error = 0.0

    def sync():
        if device == "cuda":
            torch.cuda.synchronize()

    with torch.inference_mode():
        for i in range(frames):
            if i % repeat_run == 0:
                frame = torch.rand(3, 270, 480, device=device)
            history.append(frame)
            if len(history) < size:
                for stream in streams.values():
                    assert stream.step(frame) is None
                continue

            # Exclude input generation and window assembly from all timings.
            window = torch.stack(list(history)).unsqueeze(0)
            outputs = {}
            order = list(times)
            k = i % len(order)
            for name in order[k:] + order[:k]:
                sync()
                start = time.perf_counter()
                outputs[name] = (
                    model(window) if name == "full" else streams[name].step(frame)
                )
                sync()
                if i >= size:  # prime every path on the first complete window
                    times[name].append((time.perf_counter() - start) * 1000)
            for name in streams:
                max_error = max(max_error, check_parity(outputs["full"], outputs[name]))

    return {
        "torch": torch.__version__,
        "device": device,
        "threads": torch.get_num_threads(),
        "parameters": sum(p.numel() for p in model.parameters()),
        "frames": frames,
        "repeat_run": repeat_run,
        "windows": len(times["full"]),
        "encoder_frames_including_warmup": {
            "full": (frames - size + 1) * size,
            **{name: frames - stream.reused for name, stream in streams.items()},
        },
        "max_abs_error": max_error,
        "actions_equal": True,
        "median_ms": {k: statistics.median(v) for k, v in times.items()},
        "mean_ms": {k: statistics.mean(v) for k, v in times.items()},
        "p95_ms": {
            k: sorted(v)[math.ceil(0.95 * len(v)) - 1] for k, v in times.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--frames", type=int, default=32)
    parser.add_argument(
        "--repeat-run",
        type=int,
        default=1,
        help="Number of consecutive copies of each synthetic frame (default 1)",
    )
    args = parser.parse_args()
    if args.frames < 8 or not 1 <= args.repeat_run <= args.frames:
        parser.error("Use at least eight frames and a repeat run between 1 and frames")
    print(json.dumps(benchmark(args.device, args.frames, args.repeat_run), indent=2))


if __name__ == "__main__":
    main()
