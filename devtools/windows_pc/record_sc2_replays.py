"""Play our StarCraft II replays in the real game on the owner's PC and record them at 1280x720, 30 fps.

Uses python-sc2 (burnysc2) to open each replay as an observer in the installed game, and ffmpeg's
Windows screen grabber (gdigrab) to record the game window. No overlay, no input to any online
game, no memory reading. Untested until first run on the PC (2026-12-20).

    .venv\\Scripts\\python devtools\\windows_pc\\record_sc2_replays.py ^
        docs\\starcraft2-results\\mapview\\*.SC2Replay --out .dev-data\\sc2-footage
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import subprocess
from pathlib import Path


def record(replay: Path, out_dir: Path, max_seconds: int) -> dict:
    from sc2.main import run_replay
    from sc2.observer_ai import ObserverAI

    class Watch(ObserverAI):
        async def on_step(
            self, iteration
        ):  # just watch; the game camera follows the action
            return

    out_dir.mkdir(parents=True, exist_ok=True)
    video = out_dir / f"{replay.stem}.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", "30", "-i", "title=StarCraft II",
         "-t", str(max_seconds), "-vf", "scale=1280:720", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", str(video)],
    )  # fmt: skip
    try:
        run_replay(
            Watch(), replay_path=str(replay.resolve()), realtime=True, observed_id=1
        )
    finally:
        ff.terminate()
        ff.wait(timeout=30)
    meta = {
        "schema": "bot-gameplay-capture.v1 (draft)",
        "what": "StarCraft II replay of our bot played in the real game client on the owner's PC, screen-recorded; no overlay",
        "replay": replay.name, "video": video.name, "fps": 30, "size": "1280x720",
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest() if video.exists() else None,
        "label": "demonstration (not the frozen final evaluation)",
    }  # fmt: skip
    video.with_suffix(".json").write_text(json.dumps(meta, indent=1))
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("replays", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-seconds", type=int, default=900)
    a = ap.parse_args()
    for pattern in a.replays:
        for r in sorted(glob.glob(pattern)):
            print(json.dumps(record(Path(r), Path(a.out), a.max_seconds)))


if __name__ == "__main__":
    main()
