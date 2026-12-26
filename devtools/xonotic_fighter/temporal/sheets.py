"""Two sheets to look at before training: pictures of play with their boxes, and blocked ones (dead, score table).
python -m devtools.xonotic_fighter.temporal.sheets --clip <clip.npz> --out <folder>      (live.png, blocked.png)"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import learn as le

RED, BLUE = (255, 90, 90), (90, 170, 255)


def spread(places, n: int = 12) -> list:
    """`n` of these, evenly over the whole clip."""
    places = list(places)
    return [places[int(i)] for i in np.linspace(0, len(places) - 1, min(n, len(places)))] if places else []  # fmt: skip


def choose(clip: dict) -> tuple:
    """(pictures of play with somebody in them, blocked pictures); the two never mix."""
    r = clip["rows"]
    live = [i for i in range(len(r)) if r[i, le.GOOD] and clip["boxes"][i]]
    blocked = [i for i in range(len(r)) if r[i, le.SCREEN] in (1, 2)]
    return spread(live), spread(blocked)


def sheet(clip: dict, places: list, boxes: bool):
    from PIL import Image, ImageDraw

    w, h = 480, 270
    out = Image.new("RGB", (w * 4, h * max(1, -(-len(places) // 4))))
    for n, i in enumerate(places):
        im = Image.fromarray(clip["pictures"][i]).resize((w, h))
        d, r = ImageDraw.Draw(im), clip["rows"][i]
        for side, _, left, top, right, bottom in clip["boxes"][i] if boxes else []:
            d.rectangle((left * w, top * h, right * w, bottom * h), outline=RED if side == 0 else BLUE)  # fmt: skip
        said = ("play", "dead", "score table")[int(r[le.SCREEN])]
        d.text((6, h - 16), f"{i}: {said}, we are {'red' if r[le.TEAM] == 0 else 'blue'}", fill=(255, 255, 0))  # fmt: skip
        out.paste(im, (n % 4 * w, n // 4 * h))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--clip", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    clip = le.one(a.clip)
    clip = le.align(clip, le.delay_of(clip))
    live, blocked = choose(clip)
    a.out.mkdir(parents=True, exist_ok=True)
    sheet(clip, live, True).save(a.out / "live.png")
    sheet(clip, blocked, False).save(a.out / "blocked.png")
    print(json.dumps({"live": len(live), "blocked": len(blocked), "picture_age_s": clip["delay"]}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
