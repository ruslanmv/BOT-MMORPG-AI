"""Record one game window on the owner's PC (any game): its real drawing area, 30 fps, no overlay.

    python devtools/windows_pc/game_record.py --title "Rocket League" --seconds 330 --out E:/botmmo-footage/rl/match1.mp4

Same method that worked for 0 A.D. (zad_windows.py): wait for the window, keep it on top while filming, measure its
client area in physical pixels (DPI-aware, so 125 % display scaling is handled), record that desktop rectangle with
ffmpeg and scale it to --size. Stops after --seconds (or Ctrl+C) with 'q' so the mp4 is finalized. Writes a small
provenance json next to the video. Sends no input to the game.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import zad_windows as zw  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True, help="the game window's exact title")
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument(
        "--wait", type=float, default=300, help="seconds to wait for the window"
    )
    ap.add_argument(
        "--on-top",
        action="store_true",
        help="keep the game window on top while filming",
    )
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    t0, rect = time.time(), None
    while time.time() - t0 < a.wait and rect is None:
        found = zw.raise_window(a.title) if a.on_top else bool(zw.client_rect(a.title))
        if found:
            time.sleep(2)
            rect = zw.client_rect(a.title)
        time.sleep(0.5)
    if rect is None:
        raise SystemExit(f"no window titled {a.title!r}")
    proc = subprocess.Popen(
        zw.desktop_cmd(rect, out, a.fps, a.size, int(a.seconds)), stdin=subprocess.PIPE
    )
    try:
        proc.wait(timeout=a.seconds + 60)
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        pass
    finally:
        if proc.poll() is None:
            proc.communicate(b"q", timeout=30)
    meta = {
        "schema": "pc-game-capture.v1",
        "window_title": a.title,
        "capture_area": rect,
        "size": a.size,
        "fps": a.fps,
        "seconds": a.seconds,
        "video": out.name,
        "video_sha256": hashlib.sha256(out.read_bytes()).hexdigest()
        if out.exists()
        else None,
        "note": "screen recording of the game window; no overlay, no input sent to the game",
    }
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
