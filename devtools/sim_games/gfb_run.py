"""Google Research Football recorder for the model factory (dev only; game: Apache-2.0).

Our rule-based controller (devtools/gfootball/agent.py v1) plays the left team against the
built-in AI; every `--every` steps of normal play (no kick-offs, set pieces or replays) we save
the game's own 3D frame and the label straight from the game state:

  ball_third: defence | midfield | attack   (ball x from our side: < -1/3, middle, > 1/3)

Train and test use different engine seeds (`--seed` ranges), so the fresh test is on new matches.

  xvfb-run -a .dev-data/sims/venv-gfootball/bin/python devtools/sim_games/gfb_run.py frames --matches 8 --seed 1 --out RUN
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "devtools" / "gfootball"))


def third(x: float) -> str:
    return "defence" if x < -1 / 3 else "attack" if x > 1 / 3 else "midfield"


def run_frames(args) -> dict:
    import agent
    import gfootball.env as fe
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for m in range(args.matches):
            seed = args.seed + m
            env = fe.create_environment(
                env_name="11_vs_11_easy_stochastic", representation="raw", render=True,
                other_config_options={"game_engine_random_seed": seed, "render_resolution_x": 640,
                                      "render_resolution_y": 360},
            )  # fmt: skip
            obs = env.reset()
            step, done = 0, False
            while not done and step < args.steps:
                obs, _r, done, _i = env.step([agent.act(obs[0])])
                step += 1
                o = obs[0]
                if step % args.every or o["game_mode"] != 0:
                    continue
                name = f"frame_{n:05d}.png"
                Image.fromarray(o["frame"]).resize((320, 180)).save(out / name)
                row = {"frame": name, "episode": f"seed{seed}", "step": step, "scene": third(float(o["ball"][0])),
                       "ball_x": round(float(o["ball"][0]), 3), "owner": int(o["ball_owned_team"]),
                       "score": [int(s) for s in o["score"]]}  # fmt: skip
                tf.write(json.dumps(row) + "\n")
                counts[row["scene"]] = counts.get(row["scene"], 0) + 1
                n += 1
            env.close()
    summary = {"simulator": "gfootball", "frames": n, "matches": args.matches, "seeds": [args.seed, args.seed + args.matches - 1],
               "scenes": counts, "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--matches", type=int, default=8)
    p.add_argument(
        "--steps", type=int, default=3000, help="steps per match (3000 = full match)"
    )
    p.add_argument("--every", type=int, default=10)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default=".dev-data/sims/runs/gfb")
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
