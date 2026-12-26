"""Film the game window while the player plays (own process, exact time of every frame) (dev only).

The film has ``fps`` pictures per second of GAME time. When the world runs in slow motion (speed 0.5), pictures are
taken at half the rate and the file plays them back at full rate, so walking and punching look normal and every picture
was really drawn by the game. ``<film>.times.json`` holds the clock of every picture (same clock as the player's log).
"""

from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import time
from pathlib import Path


class Film:
    def __init__(self, game, out, fps=30, speed=1.0):
        self.out = Path(out)
        w, h = game.size
        self.p = subprocess.Popen([sys.executable, __file__, "--display", game.display, "--size", f"{w}x{h}", "--fps", str(fps),
                                   "--speed", str(speed), "--out", str(out)])  # fmt: skip
        t = time.time()
        while time.time() - t < 15 and not self.out.with_suffix(".started").exists():
            time.sleep(0.02)

    def count(self):
        return None

    def close(self):
        self.p.send_signal(signal.SIGTERM)
        self.p.wait(60)
        self.out.with_suffix(".started").unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--display", required=True)
    ap.add_argument("--size", required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import mss

    w, h = (int(v) for v in a.size.split("x"))
    out, stop = Path(a.out), []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", str(a.fps), "-i", "-",
                           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "15", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)  # fmt: skip
    times, late, real = [], 0, a.fps * a.speed
    with mss.mss(display=a.display) as sct:
        box = {"left": 0, "top": 0, "width": w, "height": h}
        t0 = time.perf_counter()
        while not stop:
            due = t0 + len(times) / real
            now = time.perf_counter()
            if now < due:
                time.sleep(due - now)
            elif now > due + 0.5 / real:
                late += 1
            t = time.perf_counter()
            ff.stdin.write(sct.grab(box).raw)
            times.append(round(t, 4))
            if len(times) == 1:
                out.with_suffix(".started").write_text("1")
    ff.stdin.close()
    ff.wait(60)
    out.with_suffix(".times.json").write_text(
        json.dumps(
            {
                "fps": a.fps,
                "speed": a.speed,
                "size": [w, h],
                "late": late,
                "times": times,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
