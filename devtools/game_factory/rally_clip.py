"""Silent private Warm Up telemetry replay. No game art, audio or new trials.

One output frame per physics observation. The road is a stylized ribbon around
the planner path. Use recorded road contact for scoring, never the drawing.
"""

import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
SCALE = 6
CYAN, WHITE, GOLD = "#53f3ef", "#f6faff", "#ffcb4e"
INK, DIM = "#0b1720", "#b3c9d4"
FPS = 30


@lru_cache(maxsize=24)
def _font(size, bold=True):
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def _label(draw, pos, text, size, color=WHITE, anchor="lm", bold=True):
    draw.text(pos, text, font=_font(size, bold), fill=color, anchor=anchor)


def _load(path):
    if path.is_symlink() or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid trace")
    data = json.loads(path.read_bytes())
    for key, width, limit in (
        ("route", 2, 4000),
        ("student", 14, 1501),
        ("goals", 2, 4),
    ):
        rows = data[key]
        if not 1 <= len(rows) <= limit or any(
            len(row) != width
            or not all(math.isfinite(x) and abs(x) < 10000 for x in row)
            for row in rows
        ):
            raise ValueError("Invalid " + key)
        if any(not (400 <= x <= 1100 and -800 <= y <= -250) for x, y, *_ in rows):
            raise ValueError("Unexpected Warm Up coordinates")
    if len(data["goals"]) != 4 or data["hz"] != 10 or data["seed"] != 801:
        raise ValueError("Expected first recorded Warm Up check")
    return data


def _xy(row):
    return round((row[0] - 400) * SCALE) + 800, round((-row[1] - 250) * SCALE) + 470


def _terrain(route):
    # Decorative forest and a schematic path, generated once in world coordinates.
    rng = random.Random(801)
    pts = list(map(_xy, route))
    width, height = max(x for x, y in pts) + 950, max(y for x, y in pts) + 580
    world = Image.new("RGB", (width, height), "#42614c")
    draw = ImageDraw.Draw(world)
    for _ in range(2200):
        x, y = rng.randrange(width), rng.randrange(height)
        r = rng.randrange(20, 115)
        draw.ellipse(
            (x - r * 2, y - r, x + r * 2, y + r),
            rng.choice(("#3d604d", "#45684e", "#496e50", "#527351")),
        )
    for _ in range(17400):
        x, y = rng.randrange(width), rng.randrange(height)
        r = rng.randrange(6, 39)
        draw.ellipse((x - r + 9, y - r + 8, x + r + 11, y + r + 10), "#284a41")
        color = rng.choice(("#345d48", "#3f6744", "#547c4c", "#294f44", "#305941"))
        draw.ellipse((x - r, y - r, x + r, y + r), color)
        draw.pieslice(
            (x - r, y - r, x + r, y + r), 155, 300, "#679053" if r < 22 else "#52794b"
        )
        draw.ellipse((x - r * 0.65, y - r * 0.65, x + r * 0.55, y + r * 0.55), color)
    # Round off grid quantization for display only. Preserve both ends.
    smooth = []
    for i, p in enumerate(pts):
        k = min(i, 4, len(pts) - 1 - i)
        smooth.append(
            tuple(round(sum(axis) / len(axis)) for axis in zip(*pts[i - k : i + k + 1]))
        )
    for width, color in (
        (146, "#7f8758"),
        (124, "#ae9566"),
        (110, "#ceaf76"),
        (94, "#354045"),
        (86, "#dcdac8"),
        (80, "#565e62"),
    ):
        draw.line(smooth, color, width, joint="curve")
        for x, y in smooth[::3]:
            draw.ellipse(
                (x - width // 2, y - width // 2, x + width // 2, y + width // 2), color
            )
    for i, (p, q) in enumerate(zip(smooth, smooth[1:])):
        if not i % 3:
            draw.line([p, q], "#d4cda9", 3)
        if i % 2:
            continue
        x, y = p
        angle = math.atan2(q[1] - y, q[0] - x) + math.pi / 2
        for sign in (-1, 1):
            u, v = x + sign * 56 * math.cos(angle), y + sign * 56 * math.sin(angle)
            draw.rectangle(
                (u - 3, v - 3, u + 3, v + 3), "#f1e7d0" if i % 4 else "#d65b37"
            )
    return world


def _car(d, x, y, dx, dy):
    theta = math.atan2(-dy, dx)
    a, b = math.cos(theta), math.sin(theta)

    def polygon(points, color, offset=0):
        d.polygon(
            [
                (x + a * u - b * v + offset, y + b * u + a * v + offset)
                for u, v in points
            ],
            color,
        )

    outline = [(-26, -13), (16, -13), (24, -10), (26, 0), (24, 10), (16, 13), (-26, 13)]
    polygon(outline, "#1d3338", 5)
    polygon(outline, "#e35e30")
    polygon([(-24, -11), (17, -11), (24, -8), (24, 8), (17, 11), (-24, 11)], GOLD)
    polygon([(-17, -9), (6, -9), (14, -7), (14, 7), (6, 9), (-17, 9)], "#122931")
    polygon([(-9, -8), (4, -8), (4, 8), (-9, 8)], WHITE)
    polygon([(-26, -14), (-23, -14), (-23, 14), (-26, 14)], INK)
    for side in (-1, 1):
        polygon([(21, side * 4), (25, side * 4), (24, side * 9), (21, side * 9)], WHITE)


def _frame(world, data, i):
    rows = data["student"]
    row = rows[i]
    x, y = _xy(row)
    u, v = x - 580, y - 370
    shot = world.crop((u, v, u + W, v + H))
    d = ImageDraw.Draw(shot)

    def point(r):
        px, py = _xy(r)
        return px - u, py - v

    count = int(row[-1])
    for n, goal in enumerate(data["goals"], 1):
        gx, gy = point(goal)
        d.ellipse(
            (gx - 180, gy - 180, gx + 180, gy + 180),
            outline=CYAN if n <= count else GOLD,
            width=3,
        )
        y_tag = gy - 78
        if (
            53 < gx < W - 53
            and 25 < y_tag < 548
            and not (abs(gx - 580) < 92 and abs(y_tag - 370) < 54)
            and not (gx < 548 and y_tag < 193)
            and not (gx > 907 and y_tag < 306)
        ):
            d.rounded_rectangle((gx - 49, y_tag - 17, gx + 49, y_tag + 17), 8, fill=INK)
            _label(d, (gx, y_tag), f"CP {n:02}", 18, CYAN if n <= count else GOLD, "mm")
    if i:
        d.line([point(r) for r in rows[max(0, i - 34) : i + 1]], CYAN, 5, joint="curve")
    _car(d, 580, 370, row[3], row[4])
    d.rounded_rectangle((36, 32, 491, 119), 14, INK)
    _label(d, (57, 59), "TRIGGER RALLY   /   WARM UP", 22, WHITE)
    _label(d, (57, 92), "Neural driver    •    Telemetry replay    •    3×", 16, CYAN)
    d.rounded_rectangle((968, 32, 1244, 278), 14, INK)
    _label(d, (988, 58), "CHECKPOINTS", 15, DIM)
    _label(d, (1224, 58), f"{count} / 4", 20, WHITE, "rm")

    def mini(r):
        return 988 + (r[0] - 410) * 0.37, 90 + (-r[1] - 290) * 0.36

    d.line([mini(r) for r in data["route"]], "#5c7281", 5, joint="curve")
    if i:
        d.line([mini(r) for r in rows[: i + 1]], CYAN, 3)
    for j, r in enumerate(data["goals"]):
        px, py = mini(r)
        d.ellipse((px - 5, py - 5, px + 5, py + 5), CYAN if j < count else WHITE)
    px, py = mini(row)
    d.ellipse((px - 8, py - 8, px + 8, py + 8), GOLD, INK, 2)
    d.rounded_rectangle((36, 571, 1244, 686), 16, INK)
    _label(d, (61, 601), "SPEED", 15, DIM)
    _label(d, (61, 648), f"{math.hypot(*row[5:7]) * 3.6:.0f}", 43)
    _label(d, (134, 652), "km/h", 18, WHITE)
    _label(d, (224, 601), "STAGE TIME", 15, DIM)
    _label(d, (224, 649), f"{i // 600}:{(i % 600) / 10:04.1f}", 36)
    for name, left, value, col in (
        ("STEERING", 414, row[10], CYAN),
        ("THROTTLE", 636, row[11], CYAN),
        ("BRAKE", 838, row[12], "#fc7658"),
    ):
        _label(d, (left, 601), name, 15, DIM)
        d.rounded_rectangle((left, 640, left + 160, 652), 6, "#314556")
        zero = left + (80 if name == "STEERING" else 0)
        end = zero + round(value * (80 if name == "STEERING" else 160))
        if end != zero:
            d.rectangle((min(zero, end), 640, max(zero, end), 652), col)
        if name == "STEERING":
            d.line((zero, 633, zero, 659), WHITE, 2)
    _label(d, (1036, 601), "ROAD CONTACT", 15, DIM)
    _label(
        d,
        (1036, 647),
        "On road" if row[8] else "Off road",
        25,
        CYAN if row[8] else GOLD,
    )
    if i >= 30 and (i - 30) % 60 < 6 and i < len(rows) - 1:
        d.rounded_rectangle((36, 132, 309, 172), 9, INK)
        _label(d, (53, 153), "Forced steering + throttle", 16, GOLD)
    if i == len(rows) - 1:
        d.rounded_rectangle((363, 464, 797, 528), 12, INK)
        _label(
            d,
            (580, 496),
            "FINISH   /   4 CHECKPOINTS" if count == 4 else "DRIVE ENDED",
            24,
            WHITE,
            "mm",
        )
    return shot


def render(trace_path, out_path):
    """Render the complete first evaluation trace at 3× speed and hold its finish."""
    trace_path, out_path = Path(trace_path), Path(out_path)
    if out_path.exists() or out_path.is_symlink() or out_path.suffix.lower() != ".mp4":
        raise ValueError("Choose a new .mp4 path")
    data = _load(trace_path)
    world = _terrain(data["route"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        temp = Path(tmp) / "replay.mp4"
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-crf",
            "20",
            "-preset",
            "veryfast",
            "-movflags",
            "+faststart",
            str(temp),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            for i in range(len(data["student"])):
                raw = _frame(world, data, i).tobytes()
                proc.stdin.write(raw)
            for _ in range(FPS * 2):
                proc.stdin.write(raw)
            proc.stdin.close()
            if proc.wait(timeout=45):
                raise RuntimeError("Replay encoding failed")
        os.link(temp, out_path)
    return dict(
        path=str(out_path),
        sha256=hashlib.sha256(out_path.read_bytes()).hexdigest(),
        frames=len(data["student"]) + FPS * 2,
        fps=FPS,
        playback_speed=3,
        scope="Private telemetry replay with illustrative scenery",
    )
