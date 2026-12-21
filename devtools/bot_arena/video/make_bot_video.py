"""Short explainer videos for our bot games: a real replay + plain captions.

For each game: replay the first final-test game our frozen bot won from seat 1 (against
the built-in bot; the end card says it is one of the games won) on Kaggle's local engine, render the official replay page, record it
with Playwright (record_replay.js), then add a title card, three captions and an end
card with the real final-test score (ffmpeg). Nothing is uploaded. Lux AI 2021 is not included: its replay viewer plays at 1 turn a
second with no speed control (a 6-minute video).

    .dev-data/sims/venv-kaggle/bin/python devtools/bot_arena/video/make_bot_video.py \
        --games connectx hungry_geese planet_wars --out .dev-data/bot-videos
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MAX_REPLAY_S = 50.0

GAMES = {
    "connectx": {
        "title": "ConnectX (Connect Four)",
        "sub": "Our bot vs Kaggle's built-in negamax bot",
        "seed": 3001,
        "speed": "2",
        "captions": [
            "Our bot moves first in this game.",
            "It looks ahead as many moves as it can in 0.8 seconds.",
            "It always takes a win and always blocks four in a row.",
        ],
        "result": "Final test: won 99 of 100 new games (100 of 100 vs random)",
    },
    "hungry_geese": {
        "title": "Hungry Geese",
        "sub": "Our goose vs 3 built-in greedy geese",
        "seed": 4003,
        "speed": "4",
        "captions": [
            "Our bot is the first goose (player 1).",
            "It keeps lots of open space and stays away from other heads.",
            "It stays short on purpose: long geese trap themselves.",
        ],
        "result": "Final test: finished first in 141 of 200 new games (one seat alone would win 1 in 4)",
    },
    "planet_wars": {
        "title": "Planet Wars (Google AI Challenge)",
        "sub": "Our bot vs Kaggle's built-in nearest-enemy bot",
        "seed": 6001,
        "speed": "1",
        "captions": [
            "Our bot is player 1.",
            "Every planet keeps enough ships to survive attacks already on the way.",
            "Spare ships capture the planets that grow fastest for the fewest ships.",
        ],
        "result": "Final test: won 98 of 100 new games (100 of 100 vs random)",
    },
}


def replay_html(game: str, seed: int) -> tuple[str, list]:
    from kaggle_environments import make

    if game == "connectx":
        sys.path.insert(0, str(REPO / "devtools" / "connectx"))
        import duel

        rng = random.Random(seed)
        opening = [rng.randrange(7) for _ in range(duel.OPENING_PLIES)]
        random.seed(seed * 2)
        env = make("connectx", debug=False)
        env.run(
            [
                duel.with_opening(duel.base_agent("searcher"), opening),
                duel.with_opening(duel.base_agent("negamax"), opening),
            ]
        )
    elif game == "hungry_geese":
        sys.path.insert(0, str(REPO / "devtools" / "geese"))
        import bots

        random.seed(seed * 4)
        env = make("hungry_geese", configuration={"randomSeed": seed}, debug=False)
        env.run([bots.survivor, "greedy", "greedy", "greedy"])
    elif game == "planet_wars":
        sys.path.insert(0, str(REPO / "devtools" / "planetwars"))
        import bots

        random.seed(seed * 2)
        env = make("planet_wars", configuration={"seed": seed}, debug=False)
        env.run([bots.planner, "nearest_enemy"])
    elif game == "lux_ai_2021":
        sys.path.insert(0, str(REPO / "devtools" / "lux2021"))
        import bots

        random.seed(seed * 2)
        env = make(
            "lux_ai_2021", configuration={"seed": seed, "loglevel": 0}, debug=False
        )
        env.run([bots.builder, "simple_agent"])
    else:
        raise SystemExit(f"unknown game {game}")
    for m in [k for k in sys.modules if k in ("bots", "duel")]:
        del sys.modules[m]
    return env.render(mode="html", width=1280, height=640), [
        s.reward for s in env.steps[-1]
    ]


def esc(t: str) -> str:
    return (
        t.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\u2019")
        .replace("%", "\\%")
    )


def card(lines: list[tuple[str, int, str]], seconds: float, out: Path) -> None:
    draws = []
    y = 260
    for text, size, font in lines:
        draws.append(
            f"drawtext=fontfile={font}:text='{esc(text)}':fontsize={size}:fontcolor=white:x=(w-text_w)/2:y={y}"
        )
        y += size + 28
    vf = ",".join(draws)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x101425:s=1280x720:r=30:d={seconds}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(out),
        ],
        check=True,
    )


def make_video(game: str, out_dir: Path) -> dict:
    g = GAMES[game]
    d = out_dir / game
    d.mkdir(parents=True, exist_ok=True)
    html, rewards = replay_html(game, g["seed"])
    (d / "replay.html").write_text(html)
    rec = subprocess.run(
        [
            "node",
            str(HERE / "record_replay.js"),
            str(d / "replay.html"),
            str(d),
            g["speed"],
            "120",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(rec.stdout.strip().splitlines()[-1])
    start = info["started_at_s"]
    length = info["total_s"] - start
    factor = max(1.0, length / MAX_REPLAY_S)  # long replays are shown faster
    shown = length / factor
    # captions: three equal parts of the replay, in a box at the top
    part = shown / 3
    draws = ["drawbox=x=0:y=0:w=iw:h=64:color=black@0.55:t=fill"]
    if factor > 1.05:
        draws.append(
            f"drawtext=fontfile={FONT_REG}:text='shown {factor:.1f}x faster':fontsize=20:"
            "fontcolor=white@0.8:x=w-text_w-16:y=h-34"
        )
    for i, text in enumerate(g["captions"]):
        draws.append(
            f"drawtext=fontfile={FONT}:text='{esc(text)}':fontsize=28:fontcolor=white:"
            f"x=(w-text_w)/2:y=18:enable='between(t,{i * part:.2f},{(i + 1) * part:.2f})'"
        )
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{start:.2f}",
            "-i",
            str(d / "replay.webm"),
            "-t",
            f"{length:.2f}",
            "-vf",
            f"setpts=PTS/{factor:.4f},fps=30,scale=1280:720," + ",".join(draws),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(d / "middle.mp4"),
        ],
        check=True,
    )
    card(
        [
            (g["title"], 56, FONT),
            (g["sub"], 32, FONT_REG),
            ("A real game, not a mock-up", 26, FONT_REG),
        ],
        3.5,
        d / "title.mp4",
    )
    head, _, rest = g["result"].partition(" (")
    result_lines = [(head, 34, FONT)] + ([("(" + rest, 28, FONT_REG)] if rest else [])
    card(
        result_lines
        + [
            (
                "This replay is one of those wins, on a seed the bot never saw while it was built.",
                24,
                FONT_REG,
            ),
            (
                "Made with BOT-MMORPG-AI. Bots only where the game allows them.",
                26,
                FONT_REG,
            ),
        ],
        5,
        d / "end.mp4",
    )
    (d / "list.txt").write_text(
        "".join(f"file '{x}'\n" for x in ("title.mp4", "middle.mp4", "end.mp4"))
    )
    final = out_dir / f"{game}-bot.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(d / "list.txt"),
            "-c",
            "copy",
            str(final),
        ],
        check=True,
    )
    dur = float(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(final),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )
    meta = {
        "game": game,
        "video": str(final),
        "seconds": round(dur, 1),
        "seed": g["seed"],
        "rewards": rewards,
        "replay_speed": g["speed"],
        "shown_faster": round(factor, 2),
        "result_line": g["result"],
        "recorder": info,
    }
    (d / "video.json").write_text(json.dumps(meta, indent=1))
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--games", nargs="+", default=list(GAMES))
    ap.add_argument("--out", default=str(REPO / ".dev-data" / "bot-videos"))
    o = ap.parse_args(argv)
    out = Path(o.out).resolve()
    for game in o.games:
        print(json.dumps(make_video(game, out)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
