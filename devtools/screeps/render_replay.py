"""Draw a Screeps replay (replay.js snapshots) as a side-by-side 30 fps video: the naive bot's room and our planner's room,
same map, same start. No game code runs here; every number comes from the engine's snapshots.

    python devtools/screeps/render_replay.py .dev-data/sims/runs/screeps-replay-3002.jsonl --out evidence.mp4 \\
        --final "planner beat naive in 10 of 10 new rooms, 1.29x the points"
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, CELL = 1280, 720, 11  # two 50x50 rooms of 11 px = 550 px each
TERRAIN = {"plain": (46, 52, 64), "wall": (18, 20, 26), "swamp": (40, 70, 46)}
STRUCT = {"spawn": (255, 255, 255), "extension": (200, 200, 120), "road": (90, 90, 100), "container": (150, 110, 60),
          "constructionSite": (120, 120, 120)}  # fmt: skip
PLAYER = {
    "naive": ("Naive bot", (150, 190, 255)),
    "planner": ("Our planner", (255, 196, 0)),
}


def font(size: int):
    for f in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def room(d: ImageDraw.ImageDraw, x0: int, y0: int, lay: dict, r: dict, color) -> None:
    for x in range(50):
        for y in range(50):
            d.rectangle(
                [
                    x0 + x * CELL,
                    y0 + y * CELL,
                    x0 + (x + 1) * CELL - 1,
                    y0 + (y + 1) * CELL - 1,
                ],
                fill=TERRAIN[lay["grid"][x][y]],
            )
    for sx, sy in lay["sources"]:
        d.ellipse(
            [
                x0 + sx * CELL,
                y0 + sy * CELL,
                x0 + (sx + 1) * CELL,
                y0 + (sy + 1) * CELL,
            ],
            fill=(255, 230, 60),
        )
    cx, cy = lay["controller"]
    d.rectangle(
        [
            x0 + cx * CELL - 2,
            y0 + cy * CELL - 2,
            x0 + (cx + 1) * CELL + 2,
            y0 + (cy + 1) * CELL + 2,
        ],
        outline=(120, 255, 160),
        width=3,
    )
    for x, y, kind in r["structures"]:
        c = STRUCT.get(kind, (170, 170, 170))
        pad = 3 if kind == "road" else 1
        d.rectangle(
            [
                x0 + x * CELL + pad,
                y0 + y * CELL + pad,
                x0 + (x + 1) * CELL - pad,
                y0 + (y + 1) * CELL - pad,
            ],
            fill=c,
        )
    for x, y, energy in r["creeps"]:
        d.ellipse(
            [
                x0 + x * CELL + 1,
                y0 + y * CELL + 1,
                x0 + (x + 1) * CELL - 1,
                y0 + (y + 1) * CELL - 1,
            ],
            fill=color,
            outline=(20, 20, 20),
        )
        if energy:
            d.ellipse(
                [
                    x0 + x * CELL + 4,
                    y0 + y * CELL + 4,
                    x0 + (x + 1) * CELL - 4,
                    y0 + (y + 1) * CELL - 4,
                ],
                fill=(255, 230, 60),
            )


def card(lines) -> Image.Image:
    im = Image.new("RGB", (W, H), (14, 18, 28))
    d = ImageDraw.Draw(im)
    y = H // 2 - 30 * len(lines)
    for text, size, color in lines:
        d.text((W // 2, y), text, font=font(size), fill=color, anchor="mm")
        y += size + 26
    return im


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("replay", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--final", default="")
    ap.add_argument("--frames-per-snap", type=int, default=2)
    a = ap.parse_args(argv)
    rows = [
        json.loads(line)
        for line in a.replay.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    head, result, snaps = rows[0], rows[-1], [r for r in rows[1:] if "tick" in r]
    if not result.get("result"):
        raise SystemExit("the replay did not finish (no result line)")
    lay = head["layout"]
    with tempfile.TemporaryDirectory() as tmp:
        n = 0

        def put(im, times=1):
            nonlocal n
            for _ in range(times):
                im.save(f"{tmp}/f{n:06d}.png")
                n += 1

        put(card([("Screeps", 60, (255, 255, 255)), ("Same room, same start: the naive bot vs our planner", 30, (255, 196, 0)),
                  ("A re-run of a final-test room (same map, same bots), drawn from the engine's state", 24, (190, 200, 215))]), 60)  # fmt: skip
        for s in snaps:
            im = Image.new("RGB", (W, H), (14, 18, 28))
            d = ImageDraw.Draw(im)
            for i, p in enumerate(("naive", "planner")):
                x0, y0 = 50 + i * 630, 120
                name, color = PLAYER[p]
                r = s["rooms"][p]
                d.text((x0, 30), name, font=font(28), fill=color)
                d.text(
                    (x0, 70),
                    f"points {r['points']:,}   level {r['level']}   creeps {len(r['creeps'])}",
                    font=font(20),
                    fill=(230, 230, 230),
                )
                room(d, x0, y0, lay, r, color)
            d.text(
                (W // 2, H - 22),
                f"tick {s['tick']} of {head['ticks']}  ·  seed {head['seed']}",
                font=font(18),
                fill=(190, 200, 215),
                anchor="mm",
            )
            put(im, a.frames_per_snap)
        sc = result["scores"]
        put(card([(f"This room: planner {sc['planner']:,} vs naive {sc['naive']:,} points", 34, (255, 255, 255)),
                  (a.final or "", 28, (255, 196, 0))]), 90)  # fmt: skip
        a.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "30", "-i", f"{tmp}/f%06d.png", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(a.out)], check=True)  # fmt: skip
    print(
        json.dumps(
            {
                "video": str(a.out),
                "frames": n,
                "seconds": round(n / 30, 1),
                "scores": result["scores"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
