"""Tutorial clips: a published model answering live on recorded test-world footage (dev only).

Plays a recording the model never trained on and writes, on every frame, what the
model says (and whether the game's own answer agrees). Uses the exact published
model from Hugging Face. Output: MP4 (H.264) and a small GIF.

    .venv/bin/python devtools/sim_games/demo_video.py metadrive md-verify \
        ruslanmv/autoteach-metadrive-traffic docs/videos/metadrive-demo
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from train_from_sim import load_rows  # noqa: E402

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402


def font(size: int):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("sim")
    p.add_argument("run", help="recorded run name in .dev-data/sims/runs")
    p.add_argument(
        "repo", help="published model, e.g. ruslanmv/autoteach-flare-screens"
    )
    p.add_argument("out", help="output path without extension")
    p.add_argument("--title", default="")
    p.add_argument("--frames", type=int, default=160)
    p.add_argument("--fps", type=int, default=8)
    p.add_argument("--width", type=int, default=960)
    a = p.parse_args(argv)
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed")

    from huggingface_hub import hf_hub_download

    d = Path(".dev-data/sims/hf-downloads") / a.repo.split("/")[1]
    for f in ("model.pth", "student_manifest.json"):
        hf_hub_download(a.repo, f, local_dir=d)
    model, man = ex.load_bundle(d)  # hash-checked, weights_only
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    _, rows = load_rows(a.sim, [Path(".dev-data/sims/runs") / a.run], balanced=False)
    rows = rows[: a.frames]
    big, small = font(30), font(18)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    right = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, r in enumerate(rows):
            im = Image.open(r["path"]).convert("RGB")
            x = np.asarray(im.resize((w, h)), np.uint8)[None]
            with torch.no_grad():
                prob = torch.softmax(
                    model(torch.from_numpy(x).permute(0, 3, 1, 2).float().div(255)), 1
                )[0]
            k = int(prob.argmax())
            ok = classes[k] == r["label"]
            right += ok
            scale = a.width / im.width
            frame = im.resize(
                (a.width, int(im.height * scale)),
                Image.NEAREST if scale > 2 else Image.LANCZOS,
            )
            canvas = Image.new("RGB", (a.width, frame.height + 96), (10, 14, 24))
            canvas.paste(frame, (0, 52))
            dr = ImageDraw.Draw(canvas)
            dr.text((14, 12), a.title or a.repo, fill=(230, 235, 245), font=small)
            dr.text(
                (a.width - 250, 12),
                f"{right}/{i + 1} right so far",
                fill=(150, 160, 180),
                font=small,
            )
            col = (110, 231, 160) if ok else (255, 120, 120)
            dr.text(
                (14, frame.height + 62),
                f"AI: {classes[k].replace('_', ' ')}  {int(prob[k] * 100)}%",
                fill=col,
                font=big,
            )
            mark = (
                "✓ the game agrees"
                if ok
                else f"✗ the game says {r['label'].replace('_', ' ')}"
            )
            dr.text((a.width - 330, frame.height + 70), mark, fill=col, font=small)
            canvas.save(f"{tmp}/f{i:04d}.png")
        enc = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-framerate",
            str(a.fps),
            "-i",
            f"{tmp}/f%04d.png",
        ]
        subprocess.run(
            [
                *enc,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                str(out) + ".mp4",
            ],
            check=True,
        )
        subprocess.run(
            [
                *enc,
                "-vf",
                "fps=4,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=64[p];[s1][p]paletteuse=dither=bayer",
                str(out) + ".gif",
            ],
            check=True,
        )
    print(f"{out}.mp4 and .gif: {right}/{len(rows)} frames right")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
