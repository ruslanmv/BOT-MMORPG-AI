"""Cut sheets of concept art (3 x 4 pictures, no text in them) into the covers of planned.html.

    python devtools/next_games/cut_concept_art.py sheet1.webp sheet2.webp sheet3.webp

The pictures must be in the order of the cards on docs/planned.html. Then run public_roadmap.py --site.
"""

import html
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def main(sheets: list) -> None:
    from PIL import Image

    page = (DOCS / "planned.html").read_text(encoding="utf-8")
    names = [html.unescape(x) for x in re.findall(r"<h3>(.*?)</h3>", page)]
    tiles = []
    for sheet in sheets:
        im = Image.open(sheet).convert("RGB")
        w, h = im.width / 3, im.height / 4
        for r in range(4):
            for c in range(3):  # 3 pixels in, so no line between two pictures is left
                box = (c * w + 3, r * h + 3, (c + 1) * w - 3, (r + 1) * h - 3)
                tiles.append(im.crop(tuple(round(v) for v in box)))
    if len(tiles) != len(names):
        raise SystemExit(f"{len(tiles)} pictures for {len(names)} planned games")
    out = DOCS / "images" / "planned"
    out.mkdir(parents=True, exist_ok=True)
    for name, tile in zip(names, tiles):
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        tile.resize((480, 270), Image.LANCZOS).save(
            out / f"{slug}.jpg", quality=88, optimize=True
        )


if __name__ == "__main__":
    main(sys.argv[1:])
