"""Record a game window into the outdoor-map format (recording.py): minimap and scene crops only, five a second.

    python devtools/outdoor_map/live_record.py --exe GenshinImpact.exe --calibration <calibration.json> --seconds 40 --out <folder>

Films only the game window (ffmpeg gfxcapture, no administrator needed), cuts the confirmed minimap circle and a small
scene picture from every full picture at once and throws the full picture away. Nothing else is kept; the folder stays
on this PC. It presses nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]
import calibrate  # noqa: E402
import recording  # noqa: E402


def record(
    exe: str, cal: calibrate.Calibration, seconds: float, hz: float = 5.0, stop=None
) -> list:
    """``stop``: a file; when it appears the recording ends at once and keeps what it has."""
    import control

    w = control._find(exe)
    _, _, cw, ch = control.client_rect(w["hwnd"])
    W, H = int(cal.frame[0]), int(cal.frame[1])
    if (cw, ch) != (W, H):
        raise calibrate.NotUsable(
            f"the window is {cw}x{ch}, the calibration is for {W}x{H}"
        )
    src = f"gfxcapture=hwnd={w['hwnd']}:capture_cursor=0:max_framerate={int(hz)},hwdownload,format=bgra,scale={W}:{H},format=bgr24"
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-filter_complex", src, "-t", str(seconds), "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
    gate, frames, size, t0 = recording.FrameGate(), [], W * H * 3, None
    while len(raw := p.stdout.read(size)) == size:
        now = time.perf_counter()
        t0 = now if t0 is None else t0
        full = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        f = gate.check(now - t0, full)
        if f.reason == "ok":
            f.map = cal.crop(full)
            f.scene = cv2.resize(full, (160, 90), interpolation=cv2.INTER_AREA)
        frames.append(f)
        if stop is not None and Path(stop).exists():
            break
    p.kill()
    p.wait()
    return frames


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", default="GenshinImpact.exe")
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument(
        "--events", default="{}", help="JSON: marks and levels a person adds"
    )
    a = ap.parse_args(argv)
    cal = calibrate.Calibration.load(a.calibration)
    cal.confirmed = True  # loading a saved calibration means the player confirmed it
    frames = record(a.exe, cal, a.seconds, stop=a.out.with_name(a.out.name + ".stop"))
    m = recording.save(
        a.out,
        frames,
        events=json.loads(a.events),
        layout=cal.layout,
        source=f"live {a.exe}",
    )
    print(json.dumps({**m, "ok": sum(f.reason == "ok" for f in frames)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
