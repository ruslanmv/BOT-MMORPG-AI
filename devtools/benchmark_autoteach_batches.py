"""Measure peak RSS for identical synthetic AutoTeach loaders in fresh processes."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path


def measure(mode, count, batch_size):
    import resource

    import numpy as np
    import torch

    from bot_mmorpg.plugins.ai_training import dataset as ds

    frames = np.random.default_rng(17).integers(
        256, size=(count, 270, 480, 3), dtype=np.uint8
    )
    split = ds.ArraysForSplit(frames, np.arange(count, dtype=np.int64) % 4, ["fixture"])
    compact = mode == "compact"
    build = ds.compact_dataset if compact else ds.make_torch_dataset
    digest = hashlib.sha256()
    start = time.perf_counter()
    loader = torch.utils.data.DataLoader(
        build(split, 4),
        batch_size=batch_size,
        shuffle=True,
        generator=torch.Generator().manual_seed(17),
        collate_fn=ds.normalized_batch if compact else None,
    )
    for x, y in loader:
        digest.update(x.contiguous().numpy())
        digest.update(y.numpy())
    seconds = time.perf_counter() - start
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "peak_rss_mib": rss / (1024**2 if sys.platform == "darwin" else 1024),
        "loader_and_digest_seconds": seconds,
        "batches_sha256": digest.hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=513)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument(
        "--worker", choices=["eager", "compact"], help=argparse.SUPPRESS
    )
    args = parser.parse_args()
    if not sys.platform.startswith(("linux", "darwin")):
        parser.error("Peak RSS measurement requires Linux or macOS")
    if min(args.frames, args.batch_size) < 1:
        parser.error("Frame count and batch size must be positive")
    if args.worker:
        print(json.dumps(measure(args.worker, args.frames, args.batch_size)))
        return
    results = {}
    for mode in ("eager", "compact"):
        cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            *sys.argv[1:],
            "--worker",
            mode,
        ]
        results[mode] = json.loads(subprocess.check_output(cmd))
    if results["eager"]["batches_sha256"] != results["compact"]["batches_sha256"]:
        raise AssertionError("Normalized frames or labels differ")
    print(
        json.dumps(
            {"frames": args.frames, "batch_size": args.batch_size, **results}, indent=2
        )
    )


if __name__ == "__main__":
    main()
