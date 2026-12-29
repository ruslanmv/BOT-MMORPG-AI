"""Do the eyes find in the game who is really there? For the traces of from_seeing_to_hitting.py: allies and enemies in
view, and how many of them the eyes had. python devtools/xonotic_fighter/diagnose/eyes_in_the_game.py <folder> ..."""

import json
import sys
from pathlib import Path


def share(rows: list, who: str) -> list:
    there = found = 0
    for r in rows:
        for x0, y0, x1, y1, _ in r[who]:
            if r["dead"] or y1 - y0 < 0.06:
                continue
            there += 1
            x, y, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
            found += any(abs(v[0] - x) < 0.6 * max(w, v[2]) and abs(v[1] - y) < 0.6 * max(h, v[3]) for v in r["view"])  # fmt: skip
    return [found, there]


if __name__ == "__main__":
    for folder in sys.argv[1:]:
        rows = [r for f in sorted(Path(folder).glob("*.json")) for r in json.loads(f.read_text())]  # fmt: skip
        ms = sorted(r["answer"] for r in rows if r.get("answer"))
        print(json.dumps({"folder": folder, "found_and_there": {w: share(rows, w) for w in ("foes", "allies")},
                          "pictures_with_somebody_found": sum(bool(r["view"]) for r in rows), "pictures": len(rows),
                          "answer_ms_half_and_19_of_20": [ms[len(ms) // 2], ms[int(len(ms) * 0.95)]] if ms else None}))  # fmt: skip
