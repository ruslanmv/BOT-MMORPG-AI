"""Private 30 fps practice replays, sampled from the 75 Hz native tick stream."""

from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path
import subprocess

from bot_mmorpg.plugins.gameplay.volley_driver import (
    PRACTICE,
    load_model,
    predict,
    ready,
    render,
)
from devtools.game_factory.cli import require, save, sha
from .matches import match
from .stages import BOOK


def sampled_ticks(first, stop):
    """Preserve the final scoreboard even when the last tick falls between samples."""
    for offset in range(0, (stop - first) * 30, 75):
        yield stop - 1 if offset + 75 >= (stop - first) * 30 else first + offset // 30


def encode(states, output, start=0, seconds=180):
    if (
        output.suffix != ".mp4"
        or output.exists()
        or output.is_symlink()
        or output.with_suffix(".json").exists()
    ):
        raise ValueError("Choose a fresh MP4 path")
    if not (0 <= start < len(states) / 75 and 0 < seconds <= 180):
        raise ValueError("Bad clip range")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Do not synthesize intermediate motion or hold a score after the whistle.
    first = round(start * 75)
    stop = min(len(states), first + round(seconds * 75))
    if first >= stop:
        raise ValueError("Empty clip")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "800x600",
        "-r",
        "30",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output.absolute()),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        count = 0
        for tick in sampled_ticks(first, stop):
            frame = render(states[tick])
            encoder.stdin.write(frame.tobytes())
            count += 1
    if encoder.returncode:
        raise RuntimeError("Replay encoding failed")
    return dict(first_tick=first, stop_tick=stop, frames=count, rate=30)


def capture(work, config, output, start=0, seconds=180):
    # Replays can include the failure of a frozen student. No public release.
    book, run, infer, load = BOOK, match, predict, load_model
    if work.name in ("blobby_volley_v2", "blobby_volley_v3"):
        from bot_mmorpg.plugins.gameplay import volley_render

        if work.name == "blobby_volley_v3":
            from .returns import match as run
            from bot_mmorpg.plugins.gameplay import volley_return as network
            from bot_mmorpg.plugins.gameplay import volley_third as driver

            book = BOOK.with_name("review-v3.json")
        else:
            from .attacks import match as run
            from bot_mmorpg.plugins.gameplay import volley_attack as network
            from bot_mmorpg.plugins.gameplay import volley_second as driver

            book = BOOK.with_name("review-v2.json")
        driver.checked_engine()
        volley_render.ready()
        infer, load = network.predict, network.load_model
    else:
        ready()
    student = work / "student.json"
    freeze = work / "freeze.json"
    if require(book)["freeze_sha256"] != sha(freeze) or require(freeze)[
        "weights_sha256"
    ] != sha(student):
        raise ValueError("Use the original frozen student")
    states = []
    row = run(config, partial(infer, load(require(student))), trace=states)
    timing = encode(states, output, start, seconds)
    events = [
        dict(tick=s["tick"], score=s["score"], rival=s["rival"])
        for prev, s in zip(states, states[1:])
        if (s["score"], s["rival"]) != (prev["score"], prev["rival"])
    ]
    save(
        output.with_suffix(".json"),
        dict(
            **timing,
            student_sha256=sha(student),
            match=row,
            score_changes=events,
            video_sha256=sha(output),
            publish=False,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="Frozen blobby_volley run directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--opponent", choices=PRACTICE, default="axji-0-2")
    parser.add_argument("--delay", type=int, default=18)
    parser.add_argument("--server", type=int, choices=(0, 1), default=0)
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--seconds", type=float, default=180)
    a = parser.parse_args()
    capture(
        a.work,
        dict(
            seed=a.seed, opponent=a.opponent, delay=a.delay, player=0, server=a.server
        ),
        a.output,
        a.start,
        a.seconds,
    )
