"""Evidence video: an exact drawing of one saved final-test match of the frozen player.

The match is replayed WITHOUT graphics (that is repeatable: the same seed gives the same match, checked against the
saved score; with 3D graphics on, the engine is not repeatable: seed 5001 ended 3:2 instead of 6:2). Every game step
is drawn from the engine's own positions on a top-down pitch: our team yellow (the player our bot controls has a
white ring), the built-in team blue, the ball white.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/film_final.py --level easy --seed 5001 \
    --log docs/gfootball-results/final-easy.jsonl --out .dev-data/gfb-film
10 steps are one second of engine time; the clip is 55 s at that speed, from the part with the most goals.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agent_v6  # noqa: E402
import duel  # noqa: E402

W, H, M = 1280, 720, 60  # frame size, margin around the pitch
YELLOW, BLUE, WHITE, GREEN = (
    (40, 200, 255),
    (230, 120, 40),
    (255, 255, 255),
    (40, 120, 40),
)  # BGR


def px(x: float, y: float) -> tuple[int, int]:
    return int(M + (x + 1) / 2 * (W - 2 * M)), int(
        100 + (y + 0.42) / 0.84 * (H - 100 - M)
    )


def replay(level: str, seed: int, player=None) -> tuple[list, list]:
    import gfootball.env as fe

    env = fe.create_environment(env_name=duel.LEVELS[level], representation="raw", render=False,
                                other_config_options={"game_engine_random_seed": seed})  # fmt: skip
    obs, done, states = env.reset(), False, []
    while not done:
        o = obs[0]
        states.append({"left": [list(map(float, p)) for p in o["left_team"]],
                       "right": [list(map(float, p)) for p in o["right_team"]],
                       "ball": [float(v) for v in o["ball"]], "active": int(o["active"]),
                       "score": [int(v) for v in o["score"]]})  # fmt: skip
        obs, _r, done, _i = env.step([(player or agent_v6).act(o)])
    env.close()
    return states, [int(v) for v in obs[0]["score"]]


WHO = ["Our bot"]


def draw(s: dict, title: str) -> np.ndarray:
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = (25, 25, 25)
    a, b = px(-1, -0.42), px(1, 0.42)
    cv2.rectangle(img, a, b, GREEN, -1)
    cv2.rectangle(img, a, b, WHITE, 2)
    cv2.line(img, px(0, -0.42), px(0, 0.42), WHITE, 2)
    cv2.circle(img, px(0, 0), int(0.09 / 2 * (W - 2 * M)), WHITE, 2)
    for gx, d in ((-1, 1), (1, -1)):
        cv2.rectangle(img, px(gx, -0.24), px(gx + d * 0.3, 0.24), WHITE, 2)
        cv2.rectangle(img, px(gx, -0.044), px(gx - d * 0.03, 0.044), WHITE, 2)
    for p in s["right"]:
        cv2.circle(img, px(*p[:2]), 11, BLUE, -1)
    for i, p in enumerate(s["left"]):
        cv2.circle(img, px(*p[:2]), 11, YELLOW, -1)
        if i == s["active"]:
            cv2.circle(img, px(*p[:2]), 17, WHITE, 2)
    bx, by, bz = s["ball"]
    cv2.circle(img, px(bx, by), 6 + int(min(bz, 3)), WHITE, -1)
    cv2.putText(
        img,
        f"{WHO[0]} {s['score'][0]} : {s['score'][1]} built-in AI",
        (M, 45),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.1,
        WHITE,
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        img,
        title,
        (M, 82),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (200, 200, 200),
        1,
        cv2.LINE_AA,
    )
    return img


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="easy")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=int, default=55)
    ap.add_argument(
        "--net",
        help="film the neural network player (neural.NeuralAgent) instead of v6",
    )
    ap.add_argument("--who", default="Our bot")
    a = ap.parse_args()
    saved = next(
        r
        for r in map(json.loads, open(a.log))
        if r["seed"] == a.seed and r.get("level", a.level) == a.level
    )
    player = None
    if a.net:
        import neural

        player = neural.NeuralAgent(a.net)
    states, score = replay(a.level, a.seed, player)
    if score != [saved["ours"], saved["theirs"]]:
        raise SystemExit(
            f"replay ended {score}, saved {saved['ours']}:{saved['theirs']}: no evidence video from it"
        )
    WHO[0] = a.who
    n = a.seconds * 10
    goals = [
        i for i in range(1, len(states)) if states[i]["score"] != states[i - 1]["score"]
    ]
    start = max(
        range(0, len(states) - n, 10),
        key=lambda s: sum(s <= g < s + n - 30 for g in goals),
    )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    mp4 = out / f"final-{'net-' if a.net else ''}{a.level}-{a.seed}.mp4"
    title = (f"Final-test match, seed {a.seed}, vs built-in AI ({a.level}); ended {score[0]}:{score[1]}. "
             f"Drawn from the engine's positions, steps {start}-{start + n}")  # fmt: skip
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", "10", "-i", "-", "-vf", "fps=30", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], stdin=subprocess.PIPE)  # fmt: skip
    for s in states[start : start + n]:
        enc.stdin.write(draw(s, title).tobytes())
    enc.stdin.close()
    enc.wait()
    info = {"level": a.level, "seed": a.seed, "saved": [saved["ours"], saved["theirs"]], "replayed": score,
            "steps": [start, start + n], "goals_in_clip": sum(start <= g < start + n for g in goals), "video": str(mp4)}  # fmt: skip
    (out / f"final-{a.level}-{a.seed}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main()
