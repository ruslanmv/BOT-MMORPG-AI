"""Stage 1 of the Google Research Football clean capture (run with the gfootball venv under Xvfb).

Renders one new match (default engine seed 2001, never used for training or testing) at 1280x720:
our v1 controller plays the left team against the built-in AI; EVERY game step is one frame (no
interpolation, no duplicates on purpose). Writes a near-lossless raw.mp4 at 30 fps and truth.jsonl
(per frame: game step, ball x, the label rule's answer or null outside normal play).
Stage 2 (`presentation.py clean gfootball`) runs the approved model on every frame.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(REPO / "devtools" / "gfootball"),
    str(REPO / "devtools" / "sim_games"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=2001)
    ap.add_argument("--frames", type=int, default=1800)
    a = ap.parse_args()
    import agent
    import gfootball.env as fe
    from gfb_run import third

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = fe.create_environment(env_name="11_vs_11_easy_stochastic", representation="raw", render=True,
                                other_config_options={"game_engine_random_seed": a.seed,
                                                      "render_resolution_x": 1280, "render_resolution_y": 720})  # fmt: skip
    obs = env.reset()
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "1280x720", "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "medium",
                            "-crf", "10", "-pix_fmt", "yuv420p", str(out / "raw.mp4")], stdin=subprocess.PIPE)  # fmt: skip
    with open(out / "truth.jsonl", "w") as tf:
        for k in range(a.frames):
            obs, _r, done, _i = env.step([agent.act(obs[0])])
            o = obs[0]
            f = o["frame"]
            if f.shape[:2] != (720, 1280):
                raise SystemExit(f"frame {k} is {f.shape}")
            enc.stdin.write(f.tobytes())
            truth = third(float(o["ball"][0])) if o["game_mode"] == 0 else None
            tf.write(json.dumps({"frame": k, "step": k + 1, "ball_x": round(float(o["ball"][0]), 3), "truth": truth,
                                 "score": [int(s) for s in o["score"]]}) + "\n")  # fmt: skip
            if done:
                raise SystemExit("match ended before enough frames")
    enc.stdin.close()
    enc.wait()
    env.close()
    print(json.dumps({"out": str(out), "frames": a.frames, "seed": a.seed}))


if __name__ == "__main__":
    main()
