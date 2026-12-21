"""Miniworld play task: walk to the red box using the published "where is the red box?" model (dev only).

MiniWorld-OneRoom-v0 (Farama, Apache-2.0): a room with a red box; the episode succeeds when the agent reaches the box
(the environment's own success signal: terminated with reward > 0), within 180 steps. Actions: 0 turn left,
1 turn right, 2 move forward.

Players:
* ``hybrid``   the published model ``ruslanmv/autoteach-miniworld-box`` (left / ahead / right / not_visible, from the
               first-person picture only) + a fixed rule: left → turn left, right → turn right, ahead → forward,
               not_visible → turn left (search). The rule was written before any run.
* ``random``   a random action each step.
* ``forward``  always move forward.

    xvfb-run -a .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/mw_play.py --player hybrid \
        --bundle B --seeds 500-509 --out OUT
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

RULE = {"left": 0, "right": 1, "ahead": 2, "not_visible": 0}
NAMES = ["turn_left", "turn_right", "move_forward"]


def parse_seeds(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def main(argv=None) -> int:
    import gymnasium as gym
    import miniworld  # noqa: F401
    import numpy as np

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--player", choices=["hybrid", "random", "forward"], required=True)
    p.add_argument("--bundle")
    p.add_argument("--seeds", required=True)
    p.add_argument("--out", required=True)
    p.add_argument(
        "--video", help="save the first episode as an .mp4 (720x540 view, 10 fps)"
    )
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model = None
    if a.player == "hybrid":
        import torch
        from PIL import Image

        from bot_mmorpg.plugins.ai_training import export as ex

        model, man = ex.load_bundle(Path(a.bundle))
        model.eval()
        classes = man["label_schema"]["classes"]
        h, w = man["preprocessing"]["input_shape"][:2]

        def decide(obs):
            x = np.asarray(Image.fromarray(obs).resize((w, h)))
            with torch.no_grad():
                pr = torch.softmax(
                    model(
                        torch.from_numpy(x.copy()[None])
                        .permute(0, 3, 1, 2)
                        .float()
                        .div(255)
                    )[0],
                    0,
                ).tolist()
            k = int(max(range(len(pr)), key=pr.__getitem__))
            return {
                "class": classes[k],
                "confidence": round(pr[k], 4),
                "probabilities": {c: round(v, 4) for c, v in zip(classes, pr)},
            }

    env = gym.make(
        "MiniWorld-OneRoom-v0",
        obs_width=160,
        obs_height=120,
        render_mode="rgb_array" if a.video else None,
        window_width=720,
        window_height=540,
    )
    results = []
    for k, seed in enumerate(parse_seeds(a.seeds)):
        frames = [] if (a.video and k == 0) else None
        obs, _ = env.reset(seed=seed)
        rnd = random.Random(seed)
        rows, steps, success = [], 0, False
        while True:
            d = None
            if a.player == "hybrid":
                d = decide(obs)
                act = RULE[d["class"]]
            elif a.player == "random":
                act = rnd.randrange(3)
            else:
                act = 2
            obs, r, term, trunc, _ = env.step(act)
            steps += 1
            if frames is not None:
                frames.append(env.render())
            if a.player == "hybrid":
                rows.append({"schema": "play-events.v1", "kind": "decision", "step": steps - 1, "action": {"move": NAMES[act]},
                             "decision": d, "reward": round(float(r), 4)})  # fmt: skip
            if term or trunc:
                success = bool(term and r > 0)
                break
        res = {"seed": seed, "player": a.player, "success": success, "steps": steps}
        if a.player == "hybrid":
            rows.append({"schema": "play-events.v1", "kind": "result", **res})
            (out / f"play-events-{seed}.jsonl").write_text(
                "".join(json.dumps(x) + "\n" for x in rows)
            )
        results.append(res)
        print(json.dumps(res), flush=True)
        if frames:
            import subprocess

            hh, ww = frames[0].shape[:2]
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ww}x{hh}",
                                    "-r", "10", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", a.video],
                                   stdin=subprocess.PIPE)  # fmt: skip
            for f in frames + [frames[-1]] * 20:
                enc.stdin.write(np.ascontiguousarray(f).tobytes())
            enc.stdin.close()
            enc.wait()
    env.close()
    summ = {"player": a.player, "episodes": len(results), "success_rate": round(sum(r["success"] for r in results) / len(results), 3),
            "mean_steps": round(sum(r["steps"] for r in results) / len(results), 1), "results": results}  # fmt: skip
    (out / f"summary-{a.player}.json").write_text(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
