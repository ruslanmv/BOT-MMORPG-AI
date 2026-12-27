"""Is the picture of a capture card good? The card is opened by its NAME, never by a number: number 0 is often the webcam.

    python devtools/windows_pc/capture_card.py --seconds 60 [--name "Elgato HD60 X"] [--keep 4]

Watches only. A few pictures are kept on this PC in .dev-data/capture_card, for a person to look at."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / ".dev-data" / "capture_card"
W, H = 1280, 720


def judge(times: list, light: list, moved: list, seconds: float) -> dict:
    """Pictures a second, the longest pause, and how much of the time the picture was black or did not move."""
    if len(times) < 2:
        return {"passed": False, "pictures": len(times)}
    gaps = np.diff(times)
    still = longest = 0.0
    for gap, m in zip(gaps, moved[1:]):
        still = still + gap if m == 0 else 0.0
        longest = max(longest, still)
    out = {
        "pictures": len(times),
        "a_second": round((len(times) - 1) / (times[-1] - times[0]), 1),
        "longest_pause_s": round(float(gaps.max()), 2),
        "black_share": round(float(np.mean(np.asarray(light) < 3)), 3),
        "longest_frozen_s": round(float(longest), 1),
        "seconds": round(times[-1] - times[0], 1),
    }
    out["passed"] = bool(out["a_second"] >= 29 and out["longest_pause_s"] < 0.5 and out["black_share"] == 0
                         and out["longest_frozen_s"] < 2 and out["seconds"] >= 0.9 * seconds)  # fmt: skip
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", default="Elgato HD60 X")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--keep", type=int, default=4, help="pictures to keep for a person")
    a = ap.parse_args()
    from PIL import Image

    folder = OUT / time.strftime("%Y%m%d-%H%M%S")
    cmd = ["ffmpeg", "-v", "error", "-f", "dshow", "-rtbufsize", "256M", "-i", f"video={a.name}", "-an", "-vf", f"scale={W}:{H}",
           "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]  # fmt: skip
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
    times, light, moved, last, kept = [], [], [], None, 0
    try:
        while len(raw := p.stdout.read(W * H * 3)) == W * H * 3:
            now = time.perf_counter()
            pic = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            small = pic[::8, ::8].astype(np.int16)
            times.append(now)
            light.append(float(small.max(axis=2).mean()))
            moved.append(1.0 if last is None else float(np.abs(small - last).max()))
            last = small
            if kept < a.keep and now - times[0] >= kept * a.seconds / a.keep:
                folder.mkdir(parents=True, exist_ok=True)
                Image.fromarray(pic).save(folder / f"{kept}.jpg", quality=92)
                kept += 1
            if now - times[0] >= a.seconds:
                break
    finally:
        p.kill()
        said = p.stderr.read().decode(errors="replace").strip()
    print(json.dumps({"card": a.name, **judge(times, light, moved, a.seconds), "kept_in": str(folder) if kept else None, "ffmpeg": said[-300:]}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
