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
    p.add_argument(
        "--all-frames",
        action="store_true",
        help="play every recorded frame (smooth video); frames the game leaves "
        "unlabeled get an answer but no score",
    )
    p.add_argument("--bundle", help="a local model folder instead of the published one")
    a = p.parse_args(argv)
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed")

    from huggingface_hub import hf_hub_download

    d = Path(".dev-data/sims/hf-downloads") / a.repo.split("/")[1]
    if a.bundle:
        d = Path(a.bundle)
    else:
        for f in ("model.pth", "student_manifest.json"):
            hf_hub_download(a.repo, f, local_dir=d)
    model, man = ex.load_bundle(d)  # hash-checked, weights_only
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    run = Path(".dev-data/sims/runs") / a.run
    _, rows = load_rows(a.sim, [run], balanced=False)
    if a.all_frames:  # every frame in order; unlabeled ones are shown but not scored
        import json

        labels = {r["frame"]: r["label"] for r in rows}
        rows = []
        for line in open(run / "truth.jsonl"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if (run / r["frame"]).exists():
                rows.append(
                    {**r, "path": run / r["frame"], "label": labels.get(r["frame"])}
                )
    rows = rows[: a.frames]
    scored = 0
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
            unscored = r["label"] is None
            ok = (not unscored) and classes[k] == r["label"]
            if not unscored:
                scored += 1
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
            score = f"{right}/{scored} right so far"
            sw = dr.textlength(score, font=small)
            dr.text((a.width - sw - 14, 12), score, fill=(150, 160, 180), font=small)
            col = (
                (160, 175, 200)
                if unscored
                else (110, 231, 160)
                if ok
                else (255, 120, 120)
            )
            dr.text(
                (14, frame.height + 62),
                f"AI: {classes[k].replace('_', ' ')}  {int(prob[k] * 100)}%",
                fill=col,
                font=big,
            )
            if unscored:
                mark = (
                    "· not scored (car 12-40 m away)"
                    if a.sim == "metadrive"
                    else "· not scored"
                )
            elif ok:
                mark = "✓ the game agrees"
            else:
                mark = f"✗ the game says {r['label'].replace('_', ' ')}"
            mw = dr.textlength(mark, font=small)
            dr.text((a.width - mw - 14, frame.height + 70), mark, fill=col, font=small)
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
    print(
        f"{out}.mp4 and .gif: {right}/{scored} scored frames right ({len(rows)} frames)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
