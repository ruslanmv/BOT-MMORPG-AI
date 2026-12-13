"""Make the pictures a published model needs: a 2x2 example grid and a Game Library cover.

Picks one picture per answer from a FRESH recording (never trained on), labels it,
and writes:
  - <card_dir>/example.jpg  (model card on Hugging Face)
  - docs/images/catalog/<cover>.jpg  (Game Library card), if --cover is given

    python3 devtools/sim_games/batch/card_images.py ottd-test temperate,arctic,tropic,toyland \
        .dev-data/sims/hf/autoteach-openttd-climate --cover openttd --cover-label tropic
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[3]
RUNS = REPO / ".dev-data" / "sims" / "runs"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run")
    p.add_argument("labels", help="comma-separated answers to show (up to 4)")
    p.add_argument("card_dir")
    p.add_argument("--pick", type=int, default=5, help="which picture of each answer")
    p.add_argument("--cover", help="file name (no extension) for docs/images/catalog/")
    p.add_argument("--cover-label", help="answer to use for the cover (default: first)")
    a = p.parse_args(argv)
    run = RUNS / a.run
    rows = [json.loads(line) for line in open(run / "truth.jsonl")]
    labels = a.labels.split(",")[:4]
    tile_w, tile_h = 480, 300
    grid = Image.new("RGB", (tile_w * 2, tile_h * ((len(labels) + 1) // 2)), "white")
    d = ImageDraw.Draw(grid)
    for i, lab in enumerate(labels):
        mine = [r for r in rows if r.get("scene") == lab]
        if not mine:
            raise SystemExit(f"no '{lab}' pictures in {a.run}")
        r = mine[min(a.pick, len(mine) - 1)]
        x, y = (i % 2) * tile_w, (i // 2) * tile_h
        grid.paste(
            Image.open(run / r["frame"]).convert("RGB").resize((tile_w, tile_h)), (x, y)
        )
        d.text((x + 6, y + 6), lab, fill="white")
    out = Path(a.card_dir)
    out.mkdir(parents=True, exist_ok=True)
    grid.save(out / "example.jpg", quality=88)
    if a.cover:
        lab = a.cover_label or labels[0]
        r = [x for x in rows if x.get("scene") == lab][min(a.pick, 3)]
        im = Image.open(run / r["frame"]).convert("RGB")
        im.thumbnail((640, 480))
        im.save(REPO / "docs" / "images" / "catalog" / f"{a.cover}.jpg", quality=85)
    print(json.dumps({"example": str(out / "example.jpg"), "cover": a.cover}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
