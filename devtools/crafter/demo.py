"""Private, silent evidence from a fresh demonstration world. No final seed replays."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from devtools.crafter.evaluate import FREEZE, LIMIT, hashes, trial

DEMO_SEED = 15501


def record(model, out):
    import crafter

    if hashes(model) != json.loads(FREEZE.read_text()):
        raise ValueError("Demo must use the frozen controller")
    weights = json.loads((model / "model.pth").read_text())
    out.mkdir(exist_ok=False, parents=True)
    env = crafter.Env(seed=DEMO_SEED, size=(64, 64), length=LIMIT)
    frames = []
    result, log = trial(
        env,
        env.reset(),
        DEMO_SEED,
        "hybrid",
        weights,
        lambda obs, step: frames.append(obs.tobytes()),
    )
    # Show each observed frame once at a uniform rate over 32 seconds. Never
    # call render() again, since that can perturb the simulator random stream.
    (out / "events.json").write_text(
        json.dumps(
            {
                "duration": 32,
                "seed": DEMO_SEED,
                "observations": len(frames),
                "events": log,
            },
            indent=1,
        )
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "64x64",
            "-framerate",
            f"{len(frames)}/32",
            "-i",
            "pipe:0",
            "-vf",
            "scale=704:704:flags=neighbor,pad=1280:720:288:8:color=0x101d24,fps=30",
            "-an",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out / "private-evidence.mp4"),
        ],
        input=b"".join(frames),
        check=True,
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(record(args.model, args.out)))
