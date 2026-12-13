"""ViZDoom + Freedoom (free: MIT engine, BSD-licensed Freedoom art) as a test world (development only).

Records the first-person picture with the true answer for each picture, read from
the game's own object labels: where is the biggest (nearest) monster on screen,
``left``, ``center`` or ``right``, or ``none`` in view? That is what an aiming bot
needs. Monsters between those zones are left out (``scene: null``) so the test is
fair. The player turns around in two arenas (defend_the_center, defend_the_line)
and sometimes fires, so new monsters keep coming.

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/vizdoom_run.py \
        frames --steps 3000 --seed 1 --out .dev-data/sims/runs/doom1

Needs ``pip install vizdoom`` (it ships Freedoom; setup.sh vizdoom). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from pathlib import Path

W = 320
LEFT, CENTER_LO, CENTER_HI, RIGHT = (
    100,
    130,
    190,
    220,
)  # x zones of the monster's middle
MIN_SIZE = 12  # pixels: smaller or mostly hidden monsters are too far to matter
# the monsters of these arenas; bullet puffs, blood, fireballs and the player are not
MONSTERS = {"Demon", "DoomImp", "MarineChainsawVzd", "Zombieman", "ShotgunGuy"}
SCENARIOS = ["defend_the_center", "defend_the_line"]


def monster_scene(labels) -> str | None:
    monsters = [
        lab
        for lab in labels
        if lab.object_name in MONSTERS and min(lab.width, lab.height) >= MIN_SIZE
    ]
    if not monsters:  # "none" only when no monster at all is in view
        return (
            "none" if not any(lab.object_name in MONSTERS for lab in labels) else None
        )
    big = max(monsters, key=lambda lab: lab.width * lab.height)
    cx = big.x + big.width / 2
    if cx < LEFT:
        return "left"
    if CENTER_LO <= cx <= CENTER_HI:
        return "center"
    if cx > RIGHT:
        return "right"
    return None


def make_game(scenario: str, seed: int):
    import vizdoom as vzd

    g = vzd.DoomGame()
    g.load_config(os.path.join(vzd.scenarios_path, f"{scenario}.cfg"))
    g.set_window_visible(False)
    g.set_sound_enabled(False)
    g.set_labels_buffer_enabled(True)
    g.set_screen_resolution(vzd.ScreenResolution.RES_320X240)
    g.set_screen_format(vzd.ScreenFormat.RGB24)
    g.set_seed(seed)
    g.init()
    return g


def run_frames(args) -> dict:
    from PIL import Image

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    t0, n, episode, counts = time.monotonic(), 0, 0, {}
    games = {s: make_game(s, args.seed + i) for i, s in enumerate(SCENARIOS)}
    game = None
    turn = 0
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            if game is None or game.is_episode_finished():
                episode += 1
                scenario = SCENARIOS[episode % len(SCENARIOS)]
                game = games[scenario]
                game.new_episode()
            if rnd.random() < 0.15:
                turn = rnd.choice([0, 1, 2])  # 0 left, 1 right, 2 hold still
            buttons = [int(turn == 0), int(turn == 1), int(rnd.random() < 0.1)]
            state = game.get_state()
            if state is not None and step % args.every == 0:
                scene = monster_scene(state.labels)
                name = f"frame_{n:05d}.png"
                Image.fromarray(state.screen_buffer).save(out / name)
                row = {
                    "frame": name,
                    "step": step,
                    "episode": episode,
                    "scenario": scenario,
                    "scene": scene,
                    "monsters": sum(
                        1 for lab in state.labels if lab.object_name in MONSTERS
                    ),
                }
                tf.write(json.dumps(row) + "\n")
                k = scene or "left_out"
                counts[k] = counts.get(k, 0) + 1
                n += 1
            game.make_action(buttons, 2)
    for g in games.values():
        g.close()
    summary = {
        "simulator": "vizdoom",
        "frames": n,
        "steps": args.steps,
        "episodes": episode,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--every", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/vizdoom")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
