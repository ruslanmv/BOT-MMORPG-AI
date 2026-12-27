"""Replay one logged Neural MMO final-test game and draw it as a 30 fps video (no game code in the drawing).

    .dev-data/sims/venv-nmmo/bin/python devtools/nmmo/nmmo_video.py --seed 501 --parity 0 --opponent forager \\
        --log docs/neural-mmo-results/final-forager.jsonl --out evidence.mp4

The game is played again exactly as arena.py plays it (same seed, same bots, same sides). The video is written only if
both bots' mean life equals the logged line. Every 4th tick becomes a frame (2 frames each): the island's terrain, our
survivors (gold) and the other bot's players (blue), and how many of each are still alive.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS  # noqa: E402

COLORS = {"water": (40, 80, 140), "grass": (70, 120, 60), "forest": (35, 80, 40), "stone": (110, 110, 110),
          "void": (12, 14, 20), "foilage": (60, 110, 50), "scrub": (90, 110, 60), "tree": (30, 70, 35),
          "ore": (140, 120, 90), "crystal": (120, 150, 200), "fish": (50, 100, 160), "herb": (100, 150, 80)}  # fmt: skip


def logged(path: Path, seed: int, parity: int, opponent: str) -> dict:
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["seed"] == seed and r["a_parity"] == parity and r["b"] == opponent:
            return r
    raise SystemExit(f"seed {seed} parity {parity} vs {opponent} is not in {path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--parity", type=int, choices=[0, 1], default=0)
    ap.add_argument("--opponent", default="forager")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--every", type=int, default=4)
    a = ap.parse_args(argv)
    row = logged(a.log, a.seed, a.parity, a.opponent)

    a.log, a.out = a.log.resolve(), a.out.resolve()
    os.chdir(
        tempfile.mkdtemp(prefix="nmmo-")
    )  # nmmo writes generated maps into ./maps (as arena.py does)
    import nmmo
    from PIL import Image, ImageDraw, ImageFont

    env = nmmo.Env()
    obs, _ = env.reset(seed=a.seed)
    bots, side = {}, {}
    for aid in env.possible_agents:  # exactly as arena.play
        name = "survivor" if aid % 2 == a.parity else a.opponent
        bots[aid] = BOTS[name](aid, a.seed * 1000 + aid)
        side[aid] = "a" if name == "survivor" and aid % 2 == a.parity else "b"
    life = {aid: 0 for aid in env.possible_agents}
    horizon = env.config.HORIZON
    size, border = env.config.MAP_SIZE, env.config.MAP_BORDER
    inner = size - 2 * border
    scale = 680 // inner
    terrain = Image.new("RGB", (inner, inner))
    for r in range(inner):
        for c in range(inner):
            m = type(
                env.realm.map.tiles[r + border][c + border].material
            ).__name__.lower()
            terrain.putpixel((c, r), COLORS.get(m, (80, 80, 80)))
    terrain = terrain.resize((inner * scale, inner * scale), Image.NEAREST)
    fp = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font = ImageFont.truetype(fp, 22) if Path(fp).exists() else ImageFont.load_default()
    small = (
        ImageFont.truetype(fp, 17) if Path(fp).exists() else ImageFont.load_default()
    )
    with tempfile.TemporaryDirectory() as tmp:
        n, tick = 0, 0

        def frame() -> None:
            nonlocal n
            im = Image.new("RGB", (1280, 720), (14, 18, 28))
            im.paste(terrain, (20, 20))
            d = ImageDraw.Draw(im)
            alive = {"a": 0, "b": 0}
            for aid, p in env.realm.players.items():
                if not p.alive:
                    continue
                s = side.get(aid)
                if s is None:
                    continue
                alive[s] += 1
                r, c = p.pos
                x, y = 20 + (c - border) * scale, 20 + (r - border) * scale
                d.ellipse(
                    [x - 3, y - 3, x + scale + 3, y + scale + 3],
                    fill=(255, 196, 0) if s == "a" else (110, 170, 255),
                )
            x = 740
            d.text((x, 40), "Neural MMO 2.0", font=font, fill=(255, 255, 255))
            d.text(
                (x, 78), f"Tick {tick} of {horizon}", font=font, fill=(190, 200, 215)
            )
            d.text((x, 150), "Our survivor bots (gold)", font=font, fill=(255, 196, 0))
            d.text(
                (x, 185), f"alive {alive['a']} of 64", font=font, fill=(255, 255, 255)
            )
            d.text(
                (x, 250), f"{a.opponent} bots (blue)", font=font, fill=(110, 170, 255)
            )
            d.text(
                (x, 285), f"alive {alive['b']} of 64", font=font, fill=(255, 255, 255)
            )
            d.text(
                (x, 600),
                f"A replay of a final-test game (seed {a.seed}),",
                font=small,
                fill=(190, 200, 215),
            )
            d.text(
                (x, 626),
                "drawn from the engine's own state.",
                font=small,
                fill=(190, 200, 215),
            )
            for _ in range(2):
                im.save(f"{tmp}/f{n:06d}.png")
                n += 1

        frame()
        while env.agents and tick < horizon:  # the same loop as arena.play
            actions = {aid: bots[aid].act(obs[aid]) for aid in env.agents if aid in obs}
            obs, _r, term, trunc, _ = env.step(actions)
            tick += 1
            for aid in env.agents:
                life[aid] = tick
            if tick % a.every == 0:
                frame()
        mean = {}
        for s in ("a", "b"):
            v = [life[aid] for aid in life if side[aid] == s]
            mean[s] = round(sum(v) / len(v), 1)
        if (mean["a"], mean["b"]) != (row["mean_life_a"], row["mean_life_b"]):
            raise SystemExit(
                f"replay mean life {mean}, the log says {row['mean_life_a']} / {row['mean_life_b']}: not filmed"
            )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{tmp}/f%06d.png", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(a.out)], check=True)  # fmt: skip
    print(json.dumps({"video": str(a.out), "seed": a.seed, "mean_life": mean, "logged": [row["mean_life_a"], row["mean_life_b"]],
                      "frames": n, "seconds": round(n / 30, 1)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
