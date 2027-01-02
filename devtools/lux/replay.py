"""A calm, good-looking replay of a logged Lux AI S3 final-test game: ships glide from tile to tile, few moves a second.

    .dev-data/sims/venv-lux/bin/python devtools/lux/replay.py states  OUT.npz  [seed] [log]
    .dev-data/sims/venv-lux/bin/python devtools/lux/replay.py film    OUT.npz VIDEO.mp4 [moves a second] [match ...]
    .dev-data/sims/venv-lux/bin/python devtools/lux/replay.py still   OUT.npz PICTURE.png [move]

`states` plays the game again with the same bots and seed as duel.py and stops when the match wins differ from the log.
Everything that is drawn comes from those states; only the gliding between two moves is added.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
W, H, N, S = 1920, 1080, 24, 42  # picture, tiles a side, pixels a tile
X0, Y0 = 60, (H - N * S) // 2
FPS = 30
OURS, THEIRS = (255, 92, 92), (92, 156, 255)
GOLD = (255, 205, 84)
FONTS = "/usr/share/fonts/truetype/dejavu/DejaVuSans"


def states(out: str, seed: int = 5001, log: str = "docs/luxai-results/lux-final-seeker.jsonl") -> None:
    from bots import BOTS
    from luxai_s3.wrappers import LuxAIS3GymEnv

    rows = [json.loads(x) for x in Path(log).read_text(encoding="utf-8").splitlines()]
    row = next(r for r in rows if r["seed"] == seed and r["a_side"] == 0 and r["b"] == "seeker")
    env = LuxAIS3GymEnv(numpy_output=True)
    bots = [BOTS["planner"](0, seed), BOTS["seeker"](1, seed + 7)]
    obs, _ = env.reset(seed=seed)
    keep = {k: [] for k in ("pos", "on", "energy", "tile", "relic", "relic_on", "spots", "points", "wins")}
    for step in range(506):
        s, o = env.state, obs["player_0"]
        for k, v in (
            ("pos", s.units.position), ("on", s.units_mask), ("energy", s.units.energy), ("tile", s.map_features.tile_type),
            ("relic", s.relic_nodes), ("relic_on", s.relic_nodes_mask), ("spots", s.relic_nodes_map_weights),
            ("points", o["team_points"]), ("wins", o["team_wins"]),
        ):  # fmt: skip
            keep[k].append(np.asarray(v).copy())
        obs, _r, term, trunc, _ = env.step({f"player_{i}": bots[i].act(obs[f"player_{i}"], step) for i in range(2)})
        if bool(np.all(term["player_0"])) or bool(np.all(trunc["player_0"])):
            break
    wins = [int(v) for v in obs["player_0"]["team_wins"]]
    if wins != row["wins"]:
        raise SystemExit(f"the replay ended {wins}, the log says {row['wins']}: not saved")
    np.savez_compressed(out, seed=seed, end=wins, **{k: np.stack(v) for k, v in keep.items()})
    print("saved", len(keep["pos"]), "moves, match wins", wins)


def spot(x: float, y: float):
    return X0 + (x + 0.5) * S, Y0 + (y + 0.5) * S


_glow = {}


def glow(img, x, y, r, color, power=150):
    from PIL import Image

    key = (r, color, power)
    if key not in _glow:
        g = np.hypot(*np.mgrid[-r : r + 1, -r : r + 1]) / r
        a = np.clip(1 - g, 0, 1) ** 2 * power
        _glow[key] = Image.fromarray(np.dstack([np.full_like(a, c) for c in color] + [a]).astype("u1"), "RGBA")
    img.alpha_composite(_glow[key], (int(x) - r, int(y) - r)) if 0 <= int(x) - r and 0 <= int(y) - r else None


def ground(tile):
    """Space, nebula clouds and rocks for one state."""
    from PIL import Image, ImageDraw, ImageFilter

    rng = np.random.default_rng(3)
    img = Image.new("RGBA", (W, H), (9, 12, 26, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((X0 - 8, Y0 - 8, X0 + N * S + 8, Y0 + N * S + 8), 18, fill=(15, 20, 42, 255), outline=(52, 64, 112, 255), width=2)
    for x, y, c in zip(rng.integers(X0, X0 + N * S, 420), rng.integers(Y0, Y0 + N * S, 420), rng.integers(70, 190, 420)):
        d.point((int(x), int(y)), fill=(int(c), int(c), min(255, int(c) + 40), 255))
    for k in range(1, N):
        d.line((X0 + k * S, Y0, X0 + k * S, Y0 + N * S), fill=(28, 35, 66, 255))
        d.line((X0, Y0 + k * S, X0 + N * S, Y0 + k * S), fill=(28, 35, 66, 255))
    cloud = Image.new("RGBA", (W, H), (126, 84, 214, 0))
    c = ImageDraw.Draw(cloud)
    for x, y in np.argwhere(tile == 1):
        a, b = spot(x, y)
        c.ellipse((a - S * 0.62, b - S * 0.62, a + S * 0.62, b + S * 0.62), fill=(126, 84, 214, 150))
    img.alpha_composite(cloud.filter(ImageFilter.GaussianBlur(9)))
    d = ImageDraw.Draw(img)
    for x, y in np.argwhere(tile == 2):
        a, b = spot(x, y)
        r = np.random.default_rng(int(x * 31 + y))
        edge = [(a + math.cos(t) * S * q, b + math.sin(t) * S * q) for t, q in zip(np.arange(9) * 0.698, r.uniform(0.38, 0.5, 9))]
        d.polygon(edge, fill=(86, 92, 112, 255), outline=(128, 136, 160, 255))
        d.ellipse((a - 9, b - 7, a - 1, b + 1), fill=(66, 71, 90, 255))
    return img


_ground = {}


def picture(z, t: float, match: int):
    """The game at time t (in moves; 12.5 = half way between move 12 and 13)."""
    from PIL import Image, ImageDraw, ImageFont

    k, f = int(t), t - int(t)
    f = f * f * (3 - 2 * f)
    n = min(k + 1, len(z["pos"]) - 1)
    keys = [z["tile"][i].tobytes() for i in (k, n)]
    for i, key in zip((k, n), keys):
        if key not in _ground:
            if len(_ground) > 5:
                _ground.clear()
            _ground[key] = ground(z["tile"][i])
    here = _ground.get(keys[0]) or ground(z["tile"][k])
    img = here.copy() if keys[0] == keys[1] else Image.blend(here, _ground[keys[1]], f)  # clouds and rocks drift softly
    d = ImageDraw.Draw(img)
    for (x, y), on in zip(z["relic"][k][:, :2], z["relic_on"][k]):
        if on:
            a, b = spot(x, y)
            glow(img, a, b, 58, GOLD, 120)
            d.polygon([(a, b - 17), (a + 13, b), (a, b + 17), (a - 13, b)], fill=GOLD, outline=(255, 244, 200))
    for side, color in ((1, THEIRS), (0, OURS)):
        where = {}
        for u in range(z["pos"].shape[2]):
            if not z["on"][k][side][u]:
                continue
            p, q = z["pos"][k][side][u].astype(float), z["pos"][n][side][u].astype(float)
            if not z["on"][n][side][u] or abs(p - q).sum() > 2:
                q = p
            where.setdefault((tuple(p), tuple(q)), []).append(u)
        for (p, q), us in where.items():
            x, y = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
            a, b = spot(x, y)
            # the game's own rule: the tile belongs to a relic that is there already, and a ship on it has energy
            tile = z["spots"][n if f > 0.5 else k][int(round(x)), int(round(y))]
            scores = 0 < tile <= z["relic_on"][k].sum() // 2 and max(z["energy"][k][side][u][0] for u in us) >= 0
            glow(img, a, b, 34, GOLD if scores else color, 190 if scores else 120)
            go = math.atan2(q[1] - p[1], q[0] - p[0]) if p != q else -math.pi / 4 if side == 1 else math.pi * 3 / 4 - math.pi / 2
            if p != q:
                for j in (1, 2, 3):
                    c, e = a - math.cos(go) * (9 + 7 * j), b - math.sin(go) * (9 + 7 * j)
                    d.ellipse((c - 5 + j, e - 5 + j, c + 5 - j, e + 5 - j), fill=color + (200 - 50 * j,))
            ship = [(17, 0), (-11, 11), (-5, 0), (-11, -11)]
            d.polygon([(a + math.cos(go) * i - math.sin(go) * j, b + math.sin(go) * i + math.cos(go) * j) for i, j in ship], fill=color, outline=(255, 255, 255))
            if scores:
                d.ellipse((a - 20, b - 20, a + 20, b + 20), outline=GOLD, width=3)
            if len(us) > 1:
                d.text((a + 10, b - 22), str(len(us)), fill=(255, 255, 255), font=ImageFont.truetype(f"{FONTS}-Bold.ttf", 15))

    def say(x, y, text, size, color=(236, 240, 255), bold=True, anchor="la"):
        d.text((x, y), text, fill=color, anchor=anchor, font=ImageFont.truetype(f"{FONTS}{'-Bold' if bold else ''}.ttf", size))

    x = 1150
    say(x, 66, "Lux AI Season 3", 50)
    say(x, 130, f"Match {match + 1} of 5", 30, (150, 164, 206), False)
    pts, wins = z["points"][k], z["wins"][k]
    most = max(60, int(z["points"][match * 101 : (match + 1) * 101].max()))
    for y, name, color, i in ((215, "Our AI", OURS, 0), (400, "The other bot", THEIRS, 1)):
        d.rounded_rectangle((x, y, x + 690, y + 160), 20, fill=(18, 24, 50), outline=(52, 64, 112), width=2)
        d.rounded_rectangle((x, y, x + 12, y + 160), 6, fill=color)
        say(x + 40, y + 24, name, 34)
        say(x + 650, y + 16, str(int(pts[i])), 62, color, anchor="ra")
        d.rounded_rectangle((x + 40, y + 104, x + 490, y + 122), 9, fill=(36, 44, 80))
        w = 450 * min(1, int(pts[i]) / most)
        if w > 18:
            d.rounded_rectangle((x + 40, y + 104, x + 40 + w, y + 122), 9, fill=color)
        for j in range(5):
            c = x + 530 + j * 28
            d.ellipse((c - 9, y + 104, c + 9, y + 122), fill=GOLD if j < wins[i] else (36, 44, 80))
    say(x, 600, "How to read it", 30)
    d.polygon([(x + 18, 652), (x + 31, 669), (x + 18, 686), (x + 5, 669)], fill=GOLD)
    say(x + 56, 653, "Relic: secret tiles around it give points", 26, (190, 200, 228), False)
    d.ellipse((x + 2, 706, x + 34, 738), outline=GOLD, width=3)
    say(x + 56, 706, "This ship is scoring now", 26, (190, 200, 228), False)
    d.ellipse((x + 2, 758, x + 34, 790), fill=(104, 76, 176))
    say(x + 56, 758, "Purple cloud: ships see less here", 26, (190, 200, 228), False)
    d.ellipse((x + 4, 812, x + 32, 840), fill=(86, 92, 112), outline=(128, 136, 160))
    say(x + 56, 810, "Rock: blocks the way", 26, (190, 200, 228), False)
    d.rounded_rectangle((x, 914, x + 690, 922), 4, fill=(36, 44, 80))
    d.rounded_rectangle((x, 914, x + 690 * min(1, (t - match * 101) / 100), 922), 4, fill=(150, 164, 206))
    say(x, 936, "Real moves from the final test, drawn again and slowed down", 21, (128, 140, 180), False)
    return img.convert("RGB")


def _part(job):
    src, out, times = job
    z = dict(np.load(src))
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    p = subprocess.Popen([*cmd, "-c:v", "libx264", "-threads", "1", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for t, m in times:
        p.stdin.write(picture(z, t, m).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(out)
    return out


def film(src: str, out: str, speed: float = 3, matches=(0,)) -> None:
    # each match runs to its last move, which then stays for a second
    times = [(m * 101 + min(100, k * speed / FPS), m) for m in matches for k in range(int(100 * FPS / speed) + FPS)]
    cut = np.array_split(np.arange(len(times)), 4)
    jobs = [(src, f"{out}.{i}.mp4", [times[j] for j in part]) for i, part in enumerate(cut)]
    with Pool(4) as pool:
        made = pool.map(_part, jobs)
    Path(f"{out}.txt").write_text("".join(f"file '{Path(m).resolve()}'\n" for m in made), encoding="utf-8")
    join = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{out}.txt"]
    subprocess.run([*join, "-c", "copy", "-movflags", "+faststart", out], check=True)
    for m in [*made, f"{out}.txt"]:
        Path(m).unlink()
    print(out, round(len(times) / FPS, 1), "seconds")


if __name__ == "__main__":
    what, *a = sys.argv[1:]
    if what == "states":
        states(a[0], *([int(a[1])] if len(a) > 1 else []), *a[2:3])
    elif what == "still":
        t = float(a[2]) if len(a) > 2 else 60.5
        picture(dict(np.load(a[0])), t, int(t // 101)).save(a[1])
    else:
        film(a[0], a[1], float(a[2]) if len(a) > 2 else 3, [int(m) for m in a[3:]] or (0,))
