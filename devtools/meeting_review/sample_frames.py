"""Sample archived videos privately for blind bar review. No detector, game or network.

    python devtools/meeting_review/sample_frames.py --videos PATH --out .dev-data/review-frames

Use a local file or a folder of clips from held-out runs. Pick the budget before
reviewing. Visit clips in rounds, one midpoint per time interval in each clip.
Keep all frames at the original resolution. These are unlabelled candidates.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path

import cv2

VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
GB = 1_000_000_000


def _sample(source, i, count):
    """Sample by frame index. Timestamp is nominal for variable-rate video."""
    cap = cv2.VideoCapture(str(source))
    try:
        n, fps = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS)
        if not (
            cap.isOpened()
            and math.isfinite(n)
            and math.isfinite(fps)
            and n >= 1
            and fps > 0
        ):
            return None
        count = min(int(n), count)
        if i >= count:
            return None
        index = int(n * (i + 0.5) / count)
        if index and not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
            return None
        ok, image = cap.read()
        if not ok:
            return None
        ok, png = cv2.imencode(".png", image)
        if ok:
            return index, round(index / fps, 4), png.tobytes()
    finally:
        cap.release()


def sample(videos: Path, out: Path, max_frames=150, max_mb=500, reserve_gb=20):
    """Caps cover PNGs and the local manifest in decimal MB. No source is changed."""
    if max_frames < 1 or max_mb < 1 or reserve_gb < 15:
        raise ValueError("use positive budgets and keep at least 15 GB free")
    videos, out = videos.resolve(strict=True), out.resolve()
    if ".dev-data" not in out.parent.parts:
        raise ValueError("keep private outputs under .dev-data")
    if out.exists():
        raise FileExistsError("choose a new output folder")
    files = [videos] if videos.is_file() else sorted(videos.iterdir())
    files = [
        p
        for p in files
        if p.suffix.lower() in VIDEO and not p.is_symlink() and p.is_file()
    ]
    if not files:
        raise ValueError("no local videos found")
    # Spread a small budget across the whole sorted collection.
    if len(files) > max_frames:
        files = [
            files[int((i + 0.5) * len(files) / max_frames)] for i in range(max_frames)
        ]
    per_video, extra = divmod(max_frames, len(files))
    stats = {"saved": 0, "bytes": 0, "unavailable": 0, "stop": "schedule complete"}

    def room(folder, size):
        if stats["bytes"] + size > max_mb * 1_000_000:
            stats["stop"] = "byte cap"
        elif shutil.disk_usage(folder).free < reserve_gb * GB + size + 65536:
            stats["stop"] = "disk reserve"
        else:
            return True
        return False

    if not room(next(p for p in out.parents if p.exists()), 0):
        return stats
    out.mkdir(parents=True, exist_ok=False)
    with (out / "manifest.jsonl").open("xb") as manifest:
        for i in range(per_video + bool(extra)):
            for k, source in enumerate(files):
                count = per_video + (k < extra)
                if i >= count:
                    continue
                if not room(out, 0):
                    return stats
                frame = _sample(source, i, count)
                if frame is None:
                    stats["unavailable"] += 1
                    continue
                index, t, png = frame
                dest = out / f"explore-{k:05d}" / "pictures" / f"{index:08d}.png"
                row = {
                    "source": source.name,
                    "frame": index,
                    "nominal_s": t,
                    "file": dest.relative_to(out).as_posix(),
                }
                line = (json.dumps(row) + "\n").encode()
                size = len(png) + len(line)
                if not room(out, size):
                    return stats
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    f.write(png)
                manifest.write(line)
                manifest.flush()
                stats["bytes"] += size
                stats["saved"] += 1
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-frames", type=int, default=150)
    parser.add_argument("--max-mb", type=int, default=500)
    parser.add_argument("--reserve-gb", type=int, default=20)
    try:
        report = sample(**vars(parser.parse_args()))
    except (ValueError, OSError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps(report))
    return 0 if report["saved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
