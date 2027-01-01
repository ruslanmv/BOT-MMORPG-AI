"""Record a new practice lap with the frozen student. No desktop or sound capture."""

import argparse
from functools import partial
from pathlib import Path
import subprocess

from bot_mmorpg.plugins.gameplay.dust_driver import PRACTICE, load_model, predict
from devtools.game_factory.cli import require, save, sha
from .laps import lap


def capture(work, track, output):
    if track not in PRACTICE:
        raise ValueError("Only practice circuits can be filmed")
    path = work / "student.json"
    frozen = require(work / "freeze.json")
    if sha(path) != frozen["weights_sha256"]:
        raise ValueError("Weights changed after freeze")
    if (
        output.suffix != ".mp4"
        or output.exists()
        or output.with_suffix(".json").exists()
    ):
        raise ValueError("Choose a new .mp4 output")
    model = load_model(require(path))
    frames = []

    def trace(state, action):
        frames.append(
            [
                state["tick"],
                state["target"],
                state["kmh"],
                int(state["offroad"]),
                *action,
            ]
        )

    args = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-s",
        "1280x720",
        "-pix_fmt",
        "rgb24",
        "-framerate",
        "30",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "vflip",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-movflags",
        "+faststart",
        str(output),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        trial = lap(
            track, partial(predict, model), video_fd=encoder.stdin.fileno(), trace=trace
        )
    if encoder.returncode or len(frames) * 2 != trial["ticks"]:
        raise RuntimeError("Recording interrupted")
    save(
        output.with_suffix(".json"),
        dict(
            driver=frozen["weights_sha256"],
            clip=sha(output),
            trial=trial,
            fps=30,
            columns=["tick", "target", "kmh", "offroad", "steer", "gas", "brake"],
            frames=frames,
        ),
    )
    return trial


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("track", choices=PRACTICE)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(capture(args.work, args.track, args.output))
