"""Evidence video for the Rock-Paper-Scissors bot: real final-test games re-played on Kaggle's engine and drawn.

Kaggle's replay page shows only ~74 of 999 rounds in 43 s, so this draws the game itself from the engine's own steps:
both players' moves, round by round, and the running score. Each game is re-played with the final test's seed and
must give exactly the saved result (``docs/rps-results/final.jsonl``), or the video is not made.

    .dev-data/sims/venv-kaggle/bin/python devtools/play/rps_video.py --games statistical:5001 counter_reactionary:5001 \
        --out .dev-data/play/bots/autoteach-rps-bot/evidence.mp4
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAMES = ["ROCK", "PAPER", "SCISSORS"]
COLORS = [(180, 140, 100), (235, 235, 235), (120, 190, 255)]
W, H, FPS = 1280, 720, 30


def replay(opp: str, seed: int):
    sys.path.insert(0, str(REPO / "devtools" / "rps"))
    import duel
    from kaggle_environments import make

    random.seed(seed * 2)  # duel.play with a_first=True
    env = make("rps", debug=False)
    env.run([duel.ours("finder"), opp])
    moves = [(s[0]["action"], s[1]["action"]) for s in env.steps[1:]]
    return moves, env.steps[-1][0]["reward"]


def saved_reward(opp: str, seed: int) -> float:
    for line in (REPO / "docs/rps-results/final.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["b"] == opp and r["seed"] == seed and r["a_first"]:
            return r["reward_a"]
    raise SystemExit(f"no saved final game vs {opp} seed {seed}")


def frames(opp, seed, moves, seconds, out_dir: Path, start_index: int) -> int:
    from PIL import Image, ImageDraw, ImageFont

    big, mid, small = (ImageFont.truetype(FONT, s) for s in (50, 34, 24))
    n = int(seconds * FPS)
    score, scores = 0, []
    for a, b in moves:
        score += 0 if a == b else (1 if (a - b) % 3 == 1 else -1)
        scores.append(score)
    top = max(1, max(abs(x) for x in scores))
    for k in range(n):
        i = min(
            len(moves) - 1,
            int((k + 1) / n * len(moves)) - 1 if k < n - FPS else len(moves) - 1,
        )
        i = max(i, 0)
        im = Image.new("RGB", (W, H), (14, 18, 32))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, 56], fill=(0, 0, 0))
        d.text((W // 2, 28), f"Final-test game {seed} - our bot vs Kaggle's '{opp.replace('_', ' ')}' bot - {len(moves)} rounds",
               font=small, fill="white", anchor="mm")  # fmt: skip
        a, b = moves[i]
        for x, who, mv in (
            (320, "OUR BOT", a),
            (960, opp.replace("_", " ").upper(), b),
        ):
            d.text((x, 110), who, font=mid, fill=(200, 200, 210), anchor="mm")
            d.rounded_rectangle(
                [x - 170, 150, x + 170, 300], radius=24, fill=COLORS[mv]
            )
            d.text((x, 225), NAMES[mv], font=big, fill=(20, 20, 30), anchor="mm")
        d.text((W // 2, 225), "vs", font=mid, fill=(160, 160, 170), anchor="mm")
        d.text((W // 2, 345), f"Round {i + 1} / {len(moves)}    Score (our wins - their wins): {scores[i]:+d}",
               font=mid, fill=(255, 215, 90), anchor="mm")  # fmt: skip
        # running score line
        x0, x1, y0, y1 = 80, W - 80, 400, 690
        mid_y = (y0 + y1) // 2
        d.line([x0, mid_y, x1, mid_y], fill=(70, 70, 90), width=2)
        pts = [
            (
                x0 + (x1 - x0) * j / (len(moves) - 1),
                mid_y - (y1 - y0) / 2 * scores[j] / top,
            )
            for j in range(0, i + 1, 2)
        ]
        if len(pts) > 1:
            d.line(pts, fill=(90, 220, 140), width=4)
        d.text((x0, y0), "our bot ahead", font=small, fill=(90, 220, 140))
        d.text((x0, y1 - 26), "their bot ahead", font=small, fill=(230, 110, 110))
        im.save(out_dir / f"f{start_index + k:05d}.png")
    return n


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument(
        "--games",
        nargs="+",
        required=True,
        help="opponent:seed (final-test games, our bot moving first)",
    )
    p.add_argument("--seconds", type=float, default=24.0, help="per game")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    shown = []
    with tempfile.TemporaryDirectory() as tmp:
        work, k = Path(tmp), 0
        for g in a.games:
            opp, seed = g.split(":")
            moves, reward = replay(opp, int(seed))
            if reward != saved_reward(opp, int(seed)):
                raise SystemExit(
                    f"re-play of {g} gives {reward}, the saved final test says otherwise; no video"
                )
            k += frames(opp, int(seed), moves, a.seconds, work, k)
            shown.append({"opponent": opp, "seed": int(seed), "score": reward})
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", str(work / "f%05d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", a.out], check=True)  # fmt: skip
    print(json.dumps({"video": a.out, "games": shown}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
