"""NetHack (free, open source, NetHack General Public License) as a test world (development only).

Uses the NetHack Learning Environment (NLE, MIT). Records what a player sees, the
dungeon map around the hero drawn as a coloured terminal, with the true answer
for each picture, read from the game's own map: what is right next to the hero?
``creature`` (any monster or pet in the 8 squares around), ``doorway`` (a door,
no creature) or ``open`` (neither). A doorway without a door looks like floor, so
those pictures are left out (``scene: null``). A wandering hero explores the dungeon.

    .dev-data/sims/venv-metadrive/bin/python devtools/sim_games/nethack_run.py \
        frames --steps 4000 --seed 1 --out .dev-data/sims/runs/nethack1

Needs ``pip install nle`` (setup.sh nethack). No screen needed.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

ROWS, COLS = 13, 27  # the part of the map around the hero that is drawn
CELL_W, CELL_H = 7, 14
DOOR_CMAP = range(
    13, 17
)  # open and closed doors (NetHack 3.6 symbols), drawn in orange
DOORLESS = 12  # a doorway without a door looks like floor: those pictures are left out
COLORS = [
    (0, 0, 0), (170, 0, 0), (0, 170, 0), (170, 85, 0), (0, 0, 170), (170, 0, 170),
    (0, 170, 170), (170, 170, 170), (85, 85, 85), (255, 85, 85), (85, 255, 85),
    (255, 255, 85), (85, 85, 255), (255, 85, 255), (85, 255, 255), (255, 255, 255),
]  # fmt: skip


def neighbours_scene(glyphs, x: int, y: int) -> str | None:
    from nle import nethack as nh

    door = doorless = False
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == dy == 0:
                continue
            yy, xx = y + dy, x + dx
            if not (0 <= yy < len(glyphs) and 0 <= xx < len(glyphs[0])):
                continue
            g = int(glyphs[yy][xx])
            if nh.glyph_is_monster(g):
                return "creature"
            if nh.glyph_is_cmap(g) and g - nh.GLYPH_CMAP_OFF in DOOR_CMAP:
                door = True
            if nh.glyph_is_cmap(g) and g - nh.GLYPH_CMAP_OFF == DOORLESS:
                doorless = True
    if door:
        return "doorway"
    return None if doorless else "open"


def draw(tty_chars, tty_colors, x: int, y: int, font):
    """The terminal around the hero (map row y is terminal row y + 1)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (COLS * CELL_W, ROWS * CELL_H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    top, left = y + 1 - ROWS // 2, x - COLS // 2
    for r in range(ROWS):
        for c in range(COLS):
            tr, tc = top + r, left + c
            if 0 <= tr < len(tty_chars) and 0 <= tc < len(tty_chars[0]):
                ch = chr(int(tty_chars[tr][tc]))
                if ch != " ":
                    col = (
                        COLORS[int(tty_colors[tr][tc]) & 15]
                        if int(tty_colors[tr][tc])
                        else COLORS[7]
                    )
                    d.text((c * CELL_W, r * CELL_H), ch, fill=col, font=font)
    return img


def run_frames(args) -> dict:
    import gymnasium as gym
    import nle  # noqa: F401 -- registers the environments
    from PIL import ImageFont

    try:
        font = ImageFont.truetype("DejaVuSansMono.ttf", 12)
    except OSError:
        font = ImageFont.load_default()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    env = gym.make("NetHackScore-v0")
    obs, _ = env.reset(seed=args.seed)
    moves = list(range(1, 9))  # the eight compass directions
    t0, n, episode, counts, move = time.monotonic(), 0, 1, {}, 1
    with open(out / "truth.jsonl", "w") as tf:
        for step in range(1, args.steps + 1):
            if b"--More--" in bytes(obs["tty_chars"].tobytes()):
                action = 0  # read the message
            else:
                if rnd.random() < 0.25:
                    move = rnd.choice(moves)
                action = move
            obs, _r, term, trunc, _info = env.step(action)
            if step % args.every == 0:
                x, y = int(obs["blstats"][0]), int(obs["blstats"][1])
                scene = neighbours_scene(obs["glyphs"], x, y)
                name = f"frame_{n:05d}.png"
                draw(obs["tty_chars"], obs["tty_colors"], x, y, font).save(out / name)
                row = {"frame": name, "step": step, "episode": episode, "scene": scene}
                tf.write(json.dumps(row) + "\n")
                counts[scene or "left_out"] = counts.get(scene or "left_out", 0) + 1
                n += 1
            if term or trunc or step % args.episode_steps == 0:  # a new dungeon
                episode += 1
                obs, _ = env.reset(seed=args.seed * 1000 + episode)
    env.close()
    summary = {
        "simulator": "nethack",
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
    p.add_argument("--steps", type=int, default=4000)
    p.add_argument("--every", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument(
        "--episode-steps", type=int, default=500, help="new dungeon after this"
    )
    p.add_argument("--out", default=".dev-data/sims/runs/nethack")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
