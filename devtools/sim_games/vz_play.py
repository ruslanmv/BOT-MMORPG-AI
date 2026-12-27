"""ViZDoom play task: aim and shoot with the published "where is the monster?" model (dev only; docs/vizdoom-play.md).

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/vz_play.py --player hybrid --bundle B \
        --seeds 1000-1019 --out OUT [--video first.mp4]
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

RULE = {
    "left": "turn_left",
    "right": "turn_right",
    "center": "shoot",
    "none": "turn_left",
}
BUTTONS = {
    "turn_left": [1, 0, 0],
    "turn_right": [0, 1, 0],
    "shoot": [0, 0, 1],
    "spin": [0, 1, 1],
}
SKIP = 2


def parse_seeds(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def make_game(seed: int):
    import vizdoom as vzd

    g = vzd.DoomGame()
    g.load_config(os.path.join(vzd.scenarios_path, "defend_the_center.cfg"))
    g.set_window_visible(False)
    g.set_sound_enabled(False)
    g.set_screen_resolution(vzd.ScreenResolution.RES_320X240)
    g.set_screen_format(vzd.ScreenFormat.RGB24)
    g.add_available_game_variable(vzd.GameVariable.KILLCOUNT)
    g.set_seed(seed)
    g.init()
    return g


def main(argv=None) -> int:
    import numpy as np

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--player", choices=["hybrid", "random", "spin"], required=True)
    p.add_argument("--bundle")
    p.add_argument("--seeds", required=True)
    p.add_argument("--out", required=True)
    p.add_argument(
        "--video", help="save the first episode as an .mp4 (320x240, 17 fps)"
    )
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    decide = None
    if a.player == "hybrid":
        import torch
        from PIL import Image

        from bot_mmorpg.plugins.ai_training import export as ex

        model, man = ex.load_bundle(Path(a.bundle))
        model.eval()
        classes = man["label_schema"]["classes"]
        h, w = man["preprocessing"]["input_shape"][:2]

        def decide(img):
            x = np.asarray(Image.fromarray(img).resize((w, h)))
            with torch.no_grad():
                t = (
                    torch.from_numpy(x.copy()[None])
                    .permute(0, 3, 1, 2)
                    .float()
                    .div(255)
                )
                pr = torch.softmax(model(t)[0], 0).tolist()
            k = int(max(range(len(pr)), key=pr.__getitem__))
            return {"class": classes[k], "confidence": round(pr[k], 4)}

    results = []
    for n, seed in enumerate(parse_seeds(a.seeds)):
        g = make_game(seed)
        g.new_episode()
        rnd = random.Random(seed)
        rows, steps, frames = [], 0, ([] if (a.video and n == 0) else None)
        while not g.is_episode_finished():
            img = g.get_state().screen_buffer
            if frames is not None:
                frames.append(img.copy())
            d = None
            if a.player == "hybrid":
                d = decide(img)
                act = RULE[d["class"]]
            elif a.player == "random":
                act = rnd.choice(["turn_left", "turn_right", "shoot"])
            else:
                act = "spin"
            g.make_action(BUTTONS[act], SKIP)
            if a.player == "hybrid":
                rows.append({"schema": "play-events.v1", "kind": "decision", "step": steps, "action": {"buttons": act},
                             "decision": d})  # fmt: skip
            steps += 1
        import vizdoom as vzd

        kills = int(g.get_game_variable(vzd.GameVariable.KILLCOUNT))
        res = {
            "seed": seed,
            "player": a.player,
            "kills": kills,
            "steps": steps,
            "died": bool(g.is_player_dead()),
        }
        g.close()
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
                                    "-r", "17", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", a.video],
                                   stdin=subprocess.PIPE)  # fmt: skip
            for f in frames:
                enc.stdin.write(np.ascontiguousarray(f).tobytes())
            enc.stdin.close()
            enc.wait()
    summ = {"player": a.player, "episodes": len(results), "mean_kills": round(sum(r["kills"] for r in results) / len(results), 2),
            "results": results}  # fmt: skip
    (out / f"summary-{a.player}.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: summ[k] for k in ("player", "episodes", "mean_kills")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
