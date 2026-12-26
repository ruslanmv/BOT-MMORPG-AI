"""Replay one logged Lux AI S3 final-test game and film it with the engine's own pygame renderer (no window needed).

    SDL_VIDEODRIVER=dummy .dev-data/sims/venv-lux/bin/python devtools/lux/lux_video.py --seed 5001 --side 0 \\
        --opponent seeker --log docs/luxai-results/lux-final-seeker.jsonl --out evidence.mp4

The game is played again with the same bots, seeds and sides as duel.py; the video is written only if the match wins
equal the logged line (else it stops and says so). Each engine step becomes two frames at 30 fps, with a strip on top
that shows the step, the points and the match wins from the engine's state.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS  # noqa: E402

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")


def logged(path: Path, seed: int, side: int, opponent: str) -> dict:
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["seed"] == seed and r["a_side"] == side and r["b"] == opponent:
            return r
    raise SystemExit(f"seed {seed} side {side} vs {opponent} is not in {path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--side", type=int, choices=[0, 1], default=0)
    ap.add_argument("--opponent", default="seeker")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--frames-per-step", type=int, default=2)
    a = ap.parse_args(argv)
    row = logged(a.log, a.seed, a.side, a.opponent)

    import pygame
    from luxai_s3.wrappers import LuxAIS3GymEnv
    from PIL import Image, ImageDraw, ImageFont

    env = LuxAIS3GymEnv(numpy_output=True)
    bots = [None, None]
    bots[a.side] = BOTS["planner"](a.side, a.seed)
    bots[1 - a.side] = BOTS[a.opponent](1 - a.side, a.seed + 7)
    obs, _ = env.reset(seed=a.seed)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font = (
        ImageFont.truetype(font_path, 22)
        if Path(font_path).exists()
        else ImageFont.load_default()
    )
    colors = ["blue", "red"]  # the engine draws player 0 blue and player 1 red
    with tempfile.TemporaryDirectory() as tmp:
        n, step = 0, 0
        while True:
            env.render()
            surf = pygame.display.get_surface()
            img = Image.frombytes(
                "RGB", surf.get_size(), pygame.image.tostring(surf, "RGB")
            )
            img = img.resize((720, 720), Image.NEAREST)
            canvas = Image.new("RGB", (1280, 720), (14, 18, 28))
            canvas.paste(img, (40, 0))
            d = ImageDraw.Draw(canvas)
            wins = [int(v) for v in obs["player_0"]["team_wins"]]
            pts = [int(v) for v in obs["player_0"]["team_points"]]
            x = 800
            d.text((x, 60), "Lux AI Season 3", font=font, fill=(255, 255, 255))
            d.text((x, 100), f"Step {step} of 505", font=font, fill=(190, 200, 215))
            d.text(
                (x, 170),
                f"Our planner bot ({colors[a.side]})",
                font=font,
                fill=(255, 196, 0),
            )
            d.text(
                (x, 205),
                f"points {pts[a.side]}   matches won {wins[a.side]}",
                font=font,
                fill=(255, 255, 255),
            )
            d.text(
                (x, 270),
                f"{a.opponent} bot ({colors[1 - a.side]})",
                font=font,
                fill=(150, 190, 255),
            )
            d.text(
                (x, 305),
                f"points {pts[1 - a.side]}   matches won {wins[1 - a.side]}",
                font=font,
                fill=(255, 255, 255),
            )
            d.text(
                (x, 600),
                "A replay of a final-test game",
                font=font,
                fill=(190, 200, 215),
            )
            d.text(
                (x, 632),
                f"(seed {a.seed}), drawn by the engine.",
                font=font,
                fill=(190, 200, 215),
            )
            for _ in range(a.frames_per_step):
                canvas.save(f"{tmp}/f{n:06d}.png")
                n += 1
            act = {
                f"player_{i}": bots[i].act(obs[f"player_{i}"], step) for i in range(2)
            }
            obs, _r, term, trunc, _ = env.step(act)
            step += 1
            if (
                bool(np.all(term["player_0"]))
                or bool(np.all(trunc["player_0"]))
                or step >= 505
            ):
                break
        wins = [int(v) for v in obs["player_0"]["team_wins"]]
        if wins != row["wins"]:
            raise SystemExit(
                f"replay ended {wins}, the log says {row['wins']}: not filmed"
            )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{tmp}/f%06d.png", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(a.out)], check=True)  # fmt: skip
    print(json.dumps({"video": str(a.out), "seed": a.seed, "side": a.side, "wins": wins, "logged": row["wins"],
                      "frames": n, "seconds": round(n / 30, 1)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
