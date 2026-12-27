"""The first check of names.py on made-up prompt rows (NAMES_RULE.md). Says whether the method works, nothing about the game's own pictures.

python devtools/genshin_finder/names_try.py --seed 70001 --backgrounds <folder with jpg> --fonts a.ttf b.otf --others others.json [--sheet s.png]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import names  # noqa: E402


def row(text: str, back, font, dice):
    """48 x 320: a piece of landscape, the key, an icon, white text on a dark band."""
    from PIL import Image, ImageDraw, ImageFilter

    x, y = dice.randrange(back.width - 320), dice.randrange(back.height - 48)
    im = back.crop((x, y, x + 320, y + 48)).convert("RGB")
    dark = Image.new("RGBA", (320, 48), (0, 0, 0, 0))
    d = ImageDraw.Draw(dark)
    d.rounded_rectangle((38, 9, 330, 39), 15, fill=(40, 48, 62, dice.randrange(120, 215)))  # fmt: skip
    im.paste(dark, (0, 0), dark)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((9, 14, 31, 34), 4, fill=(240, 240, 240))
    d.text((16, 15), "F", fill=(60, 60, 60), font=font)
    c = tuple(dice.randrange(60, 230) for _ in range(3))
    d.ellipse((46, 13, 68, 35), fill=c)
    d.text((76, 24), text, fill=(236, 229, 216), font=font, anchor="lm")
    if dice.random() < 0.5:
        im = im.filter(ImageFilter.GaussianBlur(dice.uniform(0.2, 0.6)))
    return np.asarray(im)[..., ::-1].copy()


def main() -> None:
    from PIL import Image, ImageFont

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--rows", type=int, default=300)
    ap.add_argument("--backgrounds", required=True)
    ap.add_argument("--fonts", nargs="+", required=True)
    ap.add_argument("--others", required=True)
    ap.add_argument("--sheet")
    a = ap.parse_args()
    dice = random.Random(a.seed)
    backs = sorted(Path(a.backgrounds).glob("**/*.jpg"))
    fonts = [ImageFont.truetype(f, s) for f in a.fonts for s in (14, 15, 16)]
    others = json.loads(Path(a.others).read_text(encoding="utf-8"))
    can = [n for n in names.known().values() if fonts[-1].getlength(n) < 235]
    todo = [(n, n) for n in dice.sample(can, min(a.rows, len(can)))] + [(None, t) for t in dice.sample(others, min(a.rows, len(others)))]  # fmt: skip
    pairs, pics = [], []
    for truth, text in todo:
        im = row(text, Image.open(dice.choice(backs)), dice.choice(fonts), dice)
        got, read = names.name(im)
        pairs.append((truth, got))
        if got != truth:
            print(json.dumps({"written": text, "read": read, "answer": got}))
        if len(pics) < 24 and dice.random() < 0.1:
            pics.append(im)
    if a.sheet and len(pics) == 24:
        Image.fromarray(np.vstack([np.hstack(pics[i : i + 3]) for i in range(0, 24, 3)])[..., ::-1]).save(a.sheet)  # fmt: skip
    print(json.dumps(names.score(pairs)))


if __name__ == "__main__":
    main()
