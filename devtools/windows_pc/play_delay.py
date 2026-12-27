"""How long after a button press does the capture card's picture change? Needed before buttons and pictures are learned together.

    python devtools/windows_pc/play_delay.py [--presses 15] [--minutes 10] [--name "Elgato HD60 X"]

The player opens a calm menu and presses right, left, right, left, once a second, so that every press moves the highlight. Ends by itself.
Only reads the controller and the card; keeps times and numbers, no pictures."""

from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / ".dev-data" / "capture_card"
W, H = 320, 180
ARROWS = {"up", "down", "left", "right"}


def moved(pic: np.ndarray, last: np.ndarray) -> float:
    """How much the most changed small square of the picture changed: a menu's highlight is small, an average hides it."""
    d = np.abs(pic - last).reshape(H // 10, 10, W // 10, 10)
    return float(d.mean(axis=(1, 3)).max())


def delays(presses: list, times: list, change: list, window: float = 0.8) -> dict:
    """The wait between each press and the first clear change of the picture. Only presses after a calm moment count."""
    t, c = np.asarray(times, float), np.asarray(change, float)
    waits, busy, nothing = [], 0, 0
    for p in presses:
        before, after = c[(t >= p - 0.3) & (t < p)], np.flatnonzero((t >= p) & (t < p + window))  # fmt: skip
        if len(before) < 5 or not len(after) or t[-1] < p + window:
            continue
        top = c[after].max()
        if top < 3:
            nothing += 1
        elif before.max() > 0.25 * top:
            busy += 1
        else:
            waits.append(
                float(t[after[np.argmax(c[after] > max(3, 3 * before.max()))]] - p)
            )
    out = {"presses": len(presses), "used": len(waits), "picture_was_busy": busy, "picture_did_not_change": nothing}  # fmt: skip
    if waits:
        mid = float(np.median(waits))
        out |= {"delay_s": round(mid, 3), "shortest_s": round(min(waits), 3), "longest_s": round(max(waits), 3),
                "near_the_middle": round(float(np.mean(np.abs(np.asarray(waits) - mid) <= 0.05)), 2)}  # fmt: skip
    # known well enough to line up buttons and pictures within a tenth of a second
    out["passed"] = len(waits) >= 8 and out["near_the_middle"] >= 0.8
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", default="Elgato HD60 X")
    ap.add_argument("--presses", type=int, default=15)
    ap.add_argument("--minutes", type=float, default=10)
    a = ap.parse_args()
    import gamepad_read

    if not (found := gamepad_read.paths()):
        raise SystemExit("no DualSense with a cable")
    presses, stop = [], threading.Event()

    def listen():
        pad, held = gamepad_read.Pad(found[0]), set()
        while not stop.is_set() and (s := pad.read()) is not None:
            now = time.perf_counter()
            if (set(s["held"]) & ARROWS) - held:
                presses.append(now)
            held = set(s["held"]) & ARROWS
        pad.close()

    cmd = ["ffmpeg", "-v", "error", "-f", "dshow", "-rtbufsize", "256M", "-i", f"video={a.name}", "-an", "-vf", f"scale={W}:{H}",
           "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-"]  # fmt: skip
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
    ear = threading.Thread(target=listen, daemon=True)
    times, change, last, done_at = [], [], None, None
    try:
        while len(raw := p.stdout.read(W * H)) == W * H:
            now = time.perf_counter()
            pic = np.frombuffer(raw, np.uint8).astype(np.int16)
            if last is None:
                ear.start()
                print("ready: press the arrows now", flush=True)
            times.append(now)
            change.append(0.0 if last is None else moved(pic, last))
            last = pic
            if done_at is None and len(presses) >= a.presses:
                done_at = now
            if (done_at and now > done_at + 1.5) or now - times[0] > a.minutes * 60:
                break
    finally:
        stop.set()
        p.kill()
        said = p.stderr.read().decode(errors="replace").strip()
    if times:
        OUT.mkdir(parents=True, exist_ok=True)
        np.savez(OUT / f"delay-{time.strftime('%Y%m%d-%H%M%S')}.npz", presses=presses, times=times, change=change)  # fmt: skip
        print(json.dumps(delays(presses, times, change)))
    if said:
        print("ffmpeg:", said[-300:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
