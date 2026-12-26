"""Draw a Robocode Tank Royale replay (Replay.java's tick log) as a 30 fps video. No game code runs here.

    python devtools/robocode/render_replay.py replay-spinner.jsonl replay-walls.jsonl --out evidence.mp4

Each tick becomes one frame (the arena is 800x600 by default; y points up). Tanks are drawn as a body, a gun line and
a name tag; bullets as dots; a bar shows each tank's energy. A title card and the end card with the battle result come
from the log itself, so the video only shows what the engine recorded.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
ARENA = (800, 600)
COLORS = {"a": (255, 196, 0), "b": (90, 170, 255)}  # ours (gold), the opponent (blue)


def font(size: int):
    for f in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def load(path: Path) -> tuple[list, dict]:
    ticks, result = [], {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("result"):
            result = row
        else:
            ticks.append(row)
    if not result:
        raise SystemExit(f"{path}: no result line (the battle did not finish)")
    return ticks, result


def to_screen(x: float, y: float, box) -> tuple[float, float]:
    x0, y0, s = box
    return x0 + x * s, y0 + (ARENA[1] - y) * s


def tank(d: ImageDraw.ImageDraw, b: dict, color, name: str, box) -> None:
    s = box[2]
    cx, cy = to_screen(b["x"], b["y"], box)
    r = 18 * s
    a = math.radians(b["dir"])
    pts = []
    for dx, dy in (
        (r, r * 0.7),
        (r, -r * 0.7),
        (-r, -r * 0.7),
        (-r, r * 0.7),
    ):  # body, turned to its direction
        pts.append(
            (
                cx + dx * math.cos(a) - dy * math.sin(a),
                cy - (dx * math.sin(a) + dy * math.cos(a)),
            )
        )
    d.polygon(pts, fill=color, outline=(20, 20, 20))
    g = math.radians(b["gun"])
    d.line(
        [(cx, cy), (cx + 28 * s * math.cos(g), cy - 28 * s * math.sin(g))],
        fill=(240, 240, 240),
        width=max(2, int(4 * s)),
    )
    d.ellipse([cx - 6 * s, cy - 6 * s, cx + 6 * s, cy + 6 * s], fill=(30, 30, 30))
    d.text((cx, cy - r - 14), name, font=font(18), fill=color, anchor="ms")


def frame(t: dict, result: dict, opponent: str, box, score_line: str) -> Image.Image:
    im = Image.new("RGB", (W, H), (14, 18, 28))
    d = ImageDraw.Draw(im)
    x0, y0, s = box
    d.rectangle(
        [x0, y0, x0 + ARENA[0] * s, y0 + ARENA[1] * s],
        fill=(34, 40, 52),
        outline=(90, 100, 120),
        width=3,
    )
    names = {
        result["id_a"]: ("Hunter (our bot)", COLORS["a"]),
        result["id_b"]: (opponent, COLORS["b"]),
    }
    for u in t["bullets"]:
        bx, by = to_screen(u["x"], u["y"], box)
        c = names.get(u["owner"], ("", (255, 255, 255)))[1]
        d.ellipse([bx - 4, by - 4, bx + 4, by + 4], fill=c)
    for b in t["bots"]:
        name, c = names.get(b["id"], ("?", (200, 200, 200)))
        tank(d, b, c, name, box)
    # side panel: round, energy bars, the battle's real result
    px = x0 + ARENA[0] * s + 30
    d.text((px, 70), "Robocode Tank Royale", font=font(26), fill=(255, 255, 255))
    d.text((px, 108), f"Round {t['round']}", font=font(22), fill=(190, 200, 215))
    y = 170
    for b in sorted(t["bots"], key=lambda b: b["id"] != result["id_a"]):
        name, c = names.get(b["id"], ("?", (200, 200, 200)))
        d.text((px, y), name, font=font(20), fill=c)
        d.rectangle([px, y + 30, px + 240, y + 48], outline=(90, 100, 120))
        d.rectangle(
            [px, y + 30, px + 2.4 * max(0.0, min(100.0, b["energy"])), y + 48], fill=c
        )
        y += 80
    d.text((px, H - 150), score_line, font=font(17), fill=(255, 255, 255))
    d.text(
        (px, H - 110),
        "A new battle, recorded from the engine.",
        font=font(15),
        fill=(190, 200, 215),
    )
    d.text(
        (px, H - 84),
        "Not one of the final-test battles.",
        font=font(15),
        fill=(190, 200, 215),
    )
    return im


def card(lines: list[tuple[str, int, tuple]]) -> Image.Image:
    im = Image.new("RGB", (W, H), (14, 18, 28))
    d = ImageDraw.Draw(im)
    y = H // 2 - 30 * len(lines)
    for text, size, color in lines:
        d.text((W // 2, y), text, font=font(size), fill=color, anchor="mm")
        y += size + 26
    return im


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("replays", nargs="+", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument(
        "--final", default="", help="the real final-test line for the end card"
    )
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args(argv)
    s = min((W - 560) / ARENA[0], (H - 80) / ARENA[1])
    box = (40, (H - ARENA[1] * s) / 2, s)
    with tempfile.TemporaryDirectory() as tmp:
        n = 0

        def put(im: Image.Image, times: int = 1) -> None:
            nonlocal n
            for _ in range(times):
                im.save(f"{tmp}/f{n:06d}.png")
                n += 1

        put(card([("Robocode Tank Royale", 54, (255, 255, 255)), ("Our bot Hunter vs the sample bots", 32, (255, 196, 0)),
                  ("Real battles, recorded tick by tick from the official engine", 24, (190, 200, 215))]), 2 * a.fps)  # fmt: skip
        for path in a.replays:
            ticks, result = load(path)
            line = f"This battle: {result['a']} {result['score_a']} - {result['score_b']} {result['b']}"
            put(
                card(
                    [
                        (f"Hunter vs {result['b']}", 46, (255, 255, 255)),
                        (line, 26, (255, 196, 0)),
                    ]
                ),
                a.fps,
            )
            for t in ticks:
                put(frame(t, result, result["b"], box, line))
        if a.final:
            put(
                card(
                    [
                        ("The final test (run once, new battles)", 34, (255, 255, 255)),
                        (a.final, 30, (255, 196, 0)),
                    ]
                ),
                3 * a.fps,
            )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(a.fps), "-i", f"{tmp}/f%06d.png",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(a.out)],
                       check=True)  # fmt: skip
    print(
        json.dumps({"video": str(a.out), "frames": n, "seconds": round(n / a.fps, 1)})
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
