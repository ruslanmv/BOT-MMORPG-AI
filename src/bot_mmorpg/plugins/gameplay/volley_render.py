"""Private viewer for Blobby Volley 2 states. Reads the owner's local game art.

Sprite frames, anchors and shadows follow Blobby Volley 2 RenderManager(SDL).
The scoreboard is specific to this viewer. No game files are extracted.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import zipfile
from functools import lru_cache
from pathlib import Path

# Debian blobby-data 1.1.1+ds-1. Verify the bytes before opening either archive.
ART = {
    "backgrounds.zip": "a5298d20c9c6c16ddbb6c64e8453f45178b386e0566f973bd15835147a9a2322",
    "gfx.zip": "0fe6befbba9c08661d38fe428f873f26956af90d8bf5499bc8628d392e427767",
}
COLORS = ((10, 203, 255), (255, 108, 24))


def _root():
    root = Path(os.environ.get("BOTMMO_BLOBBY_ART", "/usr/share/blobby"))
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("Blobby Volley 2 needs its local art folder")
    return root


def _archive(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing Blobby Volley 2 {name}")
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != ART[name]:
        raise ValueError(f"Unverified Blobby Volley 2 {name}")
    return raw


def _sprite(image, color=None, alpha=255):
    # The source player frames and their shadows are greyscale. Preserve the
    # highlights when tinting. All sprites use black as the transparency key.
    mask = image.convert("L").point(lambda x: alpha if x else 0)
    if color:
        lut = [
            max(1, min(255, ((x * c) >> 8) + max(0, 5 * x - 1162)))
            for c in color
            for x in range(256)
        ]
        image = image.point(lut)
    image.putalpha(mask)
    return image


@lru_cache(maxsize=1)
def _load(backgrounds, graphics):
    from PIL import Image

    def bmp(archive, name):
        with Image.open(io.BytesIO(archive.read(name)), formats=["BMP"]) as image:
            return image.convert("RGB")

    with zipfile.ZipFile(io.BytesIO(backgrounds)) as archive:
        scene = bmp(archive, "backgrounds/strand2.bmp")
    with zipfile.ZipFile(io.BytesIO(graphics)) as archive:

        def get(name):
            return bmp(archive, f"gfx/{name}.bmp")

        ball = [_sprite(get(f"ball{i:02d}")) for i in range(1, 17)]
        ball_shadow = _sprite(get("schball"), alpha=127)
        frames = [get(f"blobbym{i}") for i in range(1, 6)]
        shadows = [get(f"sch1{i}") for i in range(1, 6)]
    blobs = [[_sprite(frame, c) for frame in frames] for c in COLORS]
    shade = [[_sprite(frame, c, 127) for frame in shadows] for c in COLORS]
    return scene, ball, ball_shadow, blobs, shade


@lru_cache(maxsize=1)
def _art(root):
    return _load(_archive(root, "backgrounds.zip"), _archive(root, "gfx.zip"))


def ready():
    """Recheck disk on discovery and on Play. Render only from verified bytes."""
    _art.cache_clear()
    _art(_root())


@lru_cache(maxsize=8)
def _font(size):
    from PIL import ImageFont

    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=32)
def _scoreboard(side, opponent, left, right, points, serve):
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (656, 72))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 5, 654, 71), radius=20, fill="#04112660")
    draw.rounded_rectangle((0, 0, 655, 66), radius=20, fill="#071C34F7")
    for pos, score in enumerate((left, right)):
        ai = pos == side
        name = "AI" if ai else opponent
        accent = "#43E0FF" if ai else "#FF994F"
        x = 225 if pos == 0 else 431
        draw.rounded_rectangle((x - 30, 5, x + 30, 61), radius=15, fill=accent)
        draw.text((x, 32), str(score), font=_font(38), fill="#06182F", anchor="mm")
        size = 27
        while size > 16 and draw.textlength(name, font=_font(size)) > 144:
            size -= 1
        draw.text(
            (111 if pos == 0 else 545, 32),
            name,
            font=_font(size),
            fill=accent,
            anchor="mm",
        )
        if serve == pos:
            sx = 24 if pos == 0 else 632
            draw.ellipse((sx - 7, 26, sx + 7, 40), fill="#FFDA52")
    draw.text(
        (328, 21), f"FIRST TO {points}", font=_font(19), fill="white", anchor="mm"
    )
    draw.text((328, 45), "WIN BY 2", font=_font(16), fill="#C2D5ED", anchor="mm")
    return image


def render(state):
    """Return one 800×600 RGB frame at the actual physics positions."""
    scene, ball, ball_shadow, blobs, shadows = _art(_root())
    frame = scene.copy()
    raw = state["raw"]
    side = int(state["side"] == "right")
    board = _scoreboard(
        side,
        state["opponent"],
        int(raw[13]),
        int(raw[14]),
        state["points"],
        -1 if state["done"] else int(raw[15]),
    )
    frame.paste(board, (72, 12), board)
    bx, by = raw[9:11]
    players = [
        (side, int(raw[22]) % 5, *raw[1:3]),
        (1 - side, int(raw[23]) % 5, *raw[5:7]),
    ]

    def shadow(sprite, x, y):
        h = 500 - y
        frame.paste(
            sprite, (round(x + h / 4 + 16) - 64, round(490 - h / 16) - 16), sprite
        )

    shadow(ball_shadow, bx, by)
    for c, anim, x, y in players:
        shadow(shadows[c][anim], x, y)
    frame.paste(scene.crop((393, 300, 407, 600)), (393, 300))
    sprite = ball[int(raw[21] / math.tau * 16) % 16]
    frame.paste(sprite, (round(bx) - 32, round(by) - 32), sprite)
    for c, anim, x, y in players:
        sprite = blobs[c][anim]
        frame.paste(sprite, (round(x) - 37, round(y) - 44), sprite)
    return frame
