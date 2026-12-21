"""Offline synthetic EfficientNet-LSTM parity and timing probe."""

import argparse
import json
import statistics
import time

import torch

from bot_mmorpg.scripts.models_pytorch import EfficientNetLSTM, EfficientNetWindow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--frames", type=int, default=32)
    args = parser.parse_args()
    if args.frames < 8:
        parser.error("Use at least eight frames")

    torch.manual_seed(17)
    model = EfficientNetLSTM(pretrained=False).to(args.device).eval()
    stream = EfficientNetWindow(model)
    frames = torch.rand(args.frames, 3, 270, 480, device=args.device)
    size = model.temporal_frames
    times = {"full": [], "cached": []}
    max_error = 0.0

    def sync():
        if args.device == "cuda":
            torch.cuda.synchronize()

    with torch.inference_mode():
        for i, frame in enumerate(frames, 1):
            # Prime both paths before measuring the steady state.
            if i <= size:
                stream.step(frame)
                if i == size:
                    model(frames[:size].unsqueeze(0))
                continue
            outputs = {}
            for name in ("full", "cached") if i % 2 else ("cached", "full"):
                sync()
                start = time.perf_counter()
                if name == "full":
                    outputs[name] = model(frames[i - size : i].unsqueeze(0))
                else:
                    outputs[name] = stream.step(frame)
                sync()
                times[name].append((time.perf_counter() - start) * 1000)
            a, b = outputs["full"], outputs["cached"]
            torch.testing.assert_close(a, b, atol=1e-6, rtol=1e-5)
            max_error = max(max_error, (a - b).abs().max().item())

    print(
        json.dumps(
            {
                "torch": torch.__version__,
                "device": args.device,
                "threads": torch.get_num_threads(),
                "parameters": sum(p.numel() for p in model.parameters()),
                "windows": len(times["full"]),
                "max_abs_error": max_error,
                "median_ms": {k: statistics.median(v) for k, v in times.items()},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
