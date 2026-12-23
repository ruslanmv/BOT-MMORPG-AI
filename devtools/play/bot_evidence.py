"""Evidence videos (30-60 s) for runnable bot packages: real final-test games, nothing staged.

* ``kaggle``: replays final-test games our frozen bot won while moving first (in seed order, no cherry-picking),
  recorded from Kaggle's own replay page (devtools/bot_arena/video/record_replay.js), until 35 s or more; a small label
  names each game (seed, opponent, result).
* ``speedup``: one already-recorded final-test game shown faster to fit 58 s.

    .dev-data/sims/venv-kaggle/bin/python devtools/play/bot_evidence.py connectx planet-wars hungry-geese \
        --out .dev-data/play/bots
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO / "devtools" / "bot_arena" / "video"))

import bot_package as bp  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MIN_S, MAX_S = 35.0, 58.0
SPEED = {"connectx": "2", "planet_wars": "1", "hungry_geese": "4"}


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True)  # fmt: skip
    return float(out.stdout.strip())


def label(text: str) -> str:
    t = text.replace(":", r"\:").replace("'", "")
    return ("drawbox=x=0:y=0:w=iw:h=52:color=black@0.55:t=fill,"
            f"drawtext=fontfile={FONT}:text='{t}':fontsize=24:fontcolor=white:x=(w-text_w)/2:y=14")  # fmt: skip


def kaggle_games(bot_id: str, cfg: dict, work: Path) -> list:
    import make_bot_video as mbv

    game, opp = cfg["video"]["game"], cfg["video"]["opponent"]
    rows = [
        json.loads(x)
        for x in (REPO / cfg["finals"][opp]).read_text().splitlines()
        if x.strip()
    ]
    seeds = [
        r["seed"] for r in rows if r["a_won"] and r.get("a_first", r.get("seat") == 0)
    ]
    parts, total = [], 0.0
    for seed in seeds:
        d = work / f"{game}-{seed}"
        html, rewards = mbv.replay_html(game, seed)
        if (
            not rewards
            or rewards[0] is None
            or rewards[0] <= max(r or 0 for r in rewards[1:])
        ):
            continue  # the replay must reproduce the saved win
        d.mkdir(parents=True, exist_ok=True)
        (d / "replay.html").write_text(html)
        rec = subprocess.run(["node", str(REPO / "devtools/bot_arena/video/record_replay.js"), str(d / "replay.html"),
                              str(d), SPEED[game], "60"], capture_output=True, text=True, check=True)  # fmt: skip
        info = json.loads(rec.stdout.strip().splitlines()[-1])
        start, length = info["started_at_s"], info["total_s"] - info["started_at_s"]
        seg = work / f"seg-{seed}.mp4"
        text = f"Final-test game {seed} - our bot (player 1) vs {opp.replace('_', ' ')} - won"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.2f}", "-i", str(d / "replay.webm"),
                        "-t", f"{min(length, MAX_S - total):.2f}", "-vf", "fps=30,scale=1280:720," + label(text),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(seg)], check=True)  # fmt: skip
        parts.append((seed, seg))
        total += duration(seg)
        if total >= MIN_S:
            break
    return parts


def make(bot_id: str, out_root: Path) -> dict:
    cfg = bp.BOTS[bot_id]
    dest = out_root / cfg["repo"] / "evidence.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if (
            cfg["video"]["kind"] == "kaggle_long"
        ):  # one whole final-test game, shown faster to fit 58 s
            import make_bot_video as mbv

            game, opp = cfg["video"]["game"], cfg["video"]["opponent"]
            rows = [
                json.loads(x)
                for x in (REPO / cfg["finals"][opp]).read_text().splitlines()
                if x.strip()
            ]
            seed = next(r["seed"] for r in rows if r["a_won"] and r.get("a_first"))
            html, rewards = mbv.replay_html(game, seed)
            if not rewards or rewards[0] <= max(r or 0 for r in rewards[1:]):
                raise SystemExit(
                    f"{bot_id}: the replay of seed {seed} does not reproduce the saved win"
                )
            (work / "replay.html").write_text(html)
            # the Lux viewer has its own speed + play buttons (record_steps.js); 8x shows a 360-turn game in ~47 s
            rec = subprocess.run(["node", str(REPO / "devtools/bot_arena/video/record_steps.js"), str(work / "replay.html"),
                                  str(work), "359", "3", "150"], capture_output=True, text=True, check=True)  # fmt: skip
            info = json.loads(rec.stdout.strip().splitlines()[-1])
            start, length = info["started_at_s"], info["total_s"] - info["started_at_s"]
            f = max(1.0, length / MAX_S)
            text = f"Final-test game {seed} - our bot (orange team) vs {opp.replace('_', ' ')} - won - replay at 8x speed"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.2f}", "-i", str(work / "replay.webm"),
                            "-t", f"{length:.2f}", "-vf", f"setpts=PTS/{f:.4f},fps=30,scale=1280:720," + label(text),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dest)], check=True)  # fmt: skip
            games = [seed]
        elif cfg["video"]["kind"] == "speedup":
            src = REPO / cfg["video"]["src"]
            f = duration(src) / MAX_S
            text = f"A final-test game our goose won - shown {f:.1f}x faster"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-vf",
                            f"setpts=PTS/{f:.4f},fps=30,scale=1280:720," + label(text), "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-an", str(dest)], check=True)  # fmt: skip
            games = [src.name]
        else:
            parts = kaggle_games(bot_id, cfg, work)
            lst = work / "list.txt"
            lst.write_text("".join(f"file '{p}'\n" for _s, p in parts))
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                            "-c", "copy", str(dest)], check=True)  # fmt: skip
            games = [s for s, _p in parts]
    return {
        "id": bot_id,
        "video": str(dest),
        "seconds": round(duration(dest), 1),
        "games": games,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("ids", nargs="+")
    p.add_argument("--out", default=str(REPO / ".dev-data" / "play" / "bots"))
    a = p.parse_args(argv)
    for i in a.ids:
        print(json.dumps(make(i, Path(a.out))), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
