"""The PC's own check of the new bar finder, on pictures a person has looked at. Prints numbers only; pictures stay where they are.

    python devtools/bar_eyes/bar_check.py --with-bar .dev-data/enemy_eyes/bar --without .dev-data/enemy_eyes/no-bar

Same rule as ``healthbar.py check``: 50 pictures of each kind, a bar found on 80 %, a wrong one on at most 2 %. Both finders are shown; names of the
missed and the wrong pictures too, and the size of every box in pixels of the picture's own height.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "enemy_eyes")]
import bars  # noqa: E402
import healthbar  # noqa: E402


def look(folder, find) -> dict:
    out = {}
    for f in sorted(Path(folder).iterdir()):
        im = cv2.imread(str(f)) if f.suffix.lower() in (".png", ".jpg", ".jpeg") and not f.name.startswith("sheet_") else None  # fmt: skip
        if im is not None:
            h, w = im.shape[:2]
            out[f.name] = [(round((b[2] - b[0]) * w), round((b[3] - b[1]) * h)) for b in find(im)]  # fmt: skip
    return out


def verdict(have: dict, none: dict) -> dict:
    found, wrong = sum(map(bool, have.values())), sum(map(bool, none.values()))
    good = len(have) >= 50 and len(none) >= 50 and found >= 0.8 * len(have) and wrong <= 0.02 * len(none)  # fmt: skip
    return {"with_bar": len(have), "found": found, "without": len(none), "wrong": wrong, "pass": good,
            "missed": [k for k, v in have.items() if not v][:20], "wrong ones": {k: v for k, v in none.items() if v}, "sizes": sorted(b for v in have.values() for b in v)}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--with-bar", required=True)
    ap.add_argument("--without", required=True)
    a = ap.parse_args(argv)
    r = {n: verdict(look(a.with_bar, f), look(a.without, f)) for n, f in (("today", healthbar.find), ("new", bars.find))}  # fmt: skip
    print(json.dumps(r))
    return 0 if r["new"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
