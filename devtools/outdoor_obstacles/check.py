"""Are the labelled pictures good enough to train on? Counts, places, broken files, and a sheet of pictures to look at.

    python devtools/outdoor_obstacles/check.py <folder with tries> [<more folders>] [--sheet sheet.jpg]

Look at the sheet before the first training (twice we trained on wrong labels before anybody looked). It stays private too.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from tries import LABELS

NEED = {"pictures": 1000, "places": 5, "not open": 200}
COLOUR = {"open": (90, 200, 90), "blocked": (60, 60, 230), "climb": (40, 160, 240), "water": (230, 160, 40)}  # fmt: skip


def read(folders) -> list:
    rows = []
    for d in folders:
        for line in (Path(d) / "tries.jsonl").read_text().splitlines():
            r = json.loads(line)
            rows.append(r | {"path": str(Path(d) / r["file"])})
    return rows


def report(rows) -> dict:
    broken = [r["path"] for r in rows if r["label"] not in LABELS or cv2.imread(r["path"]) is None]  # fmt: skip
    labels, places = (
        Counter(r["label"] for r in rows),
        Counter(r["place"] for r in rows),
    )
    have = {"pictures": len(rows), "places": len(places), "not open": len(rows) - labels["open"]}  # fmt: skip
    return {
        **have,
        "labels": dict(labels),
        "always_open_is_right": round(labels["open"] / max(1, len(rows)), 3),
        "biggest_places": places.most_common(5),
        "broken": broken[:10],
        "missing": {k: v - have[k] for k, v in NEED.items() if have[k] < v},
        "ready": not broken and all(have[k] >= v for k, v in NEED.items()),
    }


def sheet(rows, out, each: int = 10) -> None:
    """``each`` pictures of every label, with an arrow where the character walked."""
    dice, lines = random.Random(1), []
    for label in LABELS:
        some = [r for r in rows if r["label"] == label]
        tiles = []
        for r in dice.sample(some, min(each, len(some))):
            im = cv2.resize(cv2.imread(r["path"]), (224, 128))
            tip = (112 + int(np.sign(r["rel"])) * 50, 60)
            cv2.arrowedLine(im, (112, 118), tip, COLOUR[label], 3, tipLength=0.3)
            cv2.putText(im, label, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOUR[label], 2)  # fmt: skip
            tiles.append(im)
        tiles += [np.zeros((128, 224, 3), np.uint8)] * (each - len(tiles))
        lines.append(np.hstack(tiles))
    cv2.imwrite(str(out), np.vstack(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    rows = read(a.folders)
    print(json.dumps(report(rows), indent=1))
    if a.sheet:
        sheet(rows, a.sheet)


if __name__ == "__main__":
    main()
