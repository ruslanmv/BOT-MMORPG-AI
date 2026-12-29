"""Evidence video: replay one saved final-test match of the frozen player with 3D graphics, keep it only if the
replay ends with the saved score, then cut a 50 s part around goals.

xvfb-run -a -s "-screen 0 1280x720x24" .dev-data/sims/venv-gfootball/bin/python devtools/gfootball/film_final.py \
    --level easy --seed 5001 --log docs/gfootball-results/final-easy.jsonl --out .dev-data/gfb-film
One frame per game step (the step the player decided on), so 10 frames are one game second.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agent_v6  # noqa: E402
import duel  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="easy")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=int, default=50)
    a = ap.parse_args()
    saved = next(json.loads(x) for x in open(a.log) if json.loads(x)["seed"] == a.seed)
    import gfootball.env as fe

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = fe.create_environment(env_name=duel.LEVELS[a.level], representation="raw", render=True,
                                other_config_options={"game_engine_random_seed": a.seed,
                                                      "render_resolution_x": 1280, "render_resolution_y": 720})  # fmt: skip
    obs = env.reset()
    raw = out / f"match-{a.level}-{a.seed}.mp4"
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "1280x720", "-r", "10", "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "18", "-pix_fmt", "yuv420p", str(raw)], stdin=subprocess.PIPE)  # fmt: skip
    done, step, score, goals = False, 0, [0, 0], []
    while not done:
        obs, _r, done, _i = env.step([agent_v6.act(obs[0])])
        step += 1
        frame = obs[0]["frame"]
        enc.stdin.write(frame.tobytes())  # RGB, 1280x720
        if list(obs[0]["score"]) != score:
            score = list(obs[0]["score"])
            goals.append({"step": step, "score": score[:]})
    enc.stdin.close()
    enc.wait()
    env.close()
    same = score == [saved["ours"], saved["theirs"]]
    info = {"level": a.level, "seed": a.seed, "saved": [saved["ours"], saved["theirs"]], "replayed": score,
            "matches_saved": same, "steps": step, "goals": goals}  # fmt: skip
    (out / f"match-{a.level}-{a.seed}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))
    if not same:
        raise SystemExit(
            "the replay does not end with the saved score: no evidence video from it"
        )


if __name__ == "__main__":
    main()
