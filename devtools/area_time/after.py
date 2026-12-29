"""Does an area that has got poor become good again? What the minutes after a low spell bring, against the first minutes of a fresh area with the jump counted.

    python devtools/area_time/after.py LOG.jsonl [JUMP_S]

This is the whole question: leave when what is still to come here is less than what a fresh area gives.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rules import rate  # noqa: E402


def table(rows, jump: float) -> None:
    fresh = [r for r in rows if r.get("known", 0) <= 3]
    print("a fresh area, the jump counted, squares a minute over the first ...")
    for m in (2, 3, 5, 8, 12):
        x = [r for r in fresh if r["minutes"] >= m or r["ended"]]
        x = [r for r in x if r["minutes"] > 0.2]
        n = sum(sum(t < 60 * m for t in r["found"]) for r in x)
        t = sum(min(r["minutes"], m) + jump / 60 for r in x)
        print(f"  {m:2d} min: {n / t:5.1f}  ({len(x)} areas)")
    print(
        "after a window with so many a minute, the next 3 and 6 minutes here (share of the cases in which they beat a fresh area's first 5)"
    )
    x = [r for r in fresh if r["minutes"] > 0.2]
    five = sum(sum(t < 300 for t in r["found"]) for r in x) / sum(min(r["minutes"], 5) + jump / 60 for r in x)  # fmt: skip
    for w in (60, 90, 150, 240):
        for lo, hi in ((0, 1), (1, 4), (4, 8), (8, 12), (12, 99)):
            out = []
            for ahead in (3, 6):
                got = []
                for r in rows:
                    f = np.array(r["found"], float)
                    for t in np.arange(w, r["minutes"] * 60 - 60 * ahead + 1, 30):
                        if lo <= rate(f, t, w) < hi:
                            got.append(float(((f > t) & (f <= t + 60 * ahead)).sum() / ahead))  # fmt: skip
                out.append(f"{np.mean(got):5.1f} ({np.mean(np.array(got) > five):4.0%}, n {len(got):4d})" if got else "    -")  # fmt: skip
            print(f"  {w:3d} s, {lo:2d}-{hi:2d}: ", "   ".join(out))


if __name__ == "__main__":
    rows = [json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()]
    table(rows, float(sys.argv[2]) if len(sys.argv) > 2 else 25.0)
