"""Practice: changes against today on the steep ones of climb_land's lands. Every run is saved at once; the same command goes on where it stopped. No test.

python devtools/rocky/climb_compare.py today,half,wide+two 946 1000 24 ROWS.jsonl [--work 4]"""

from __future__ import annotations

import json
import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climb_land as c  # noqa: E402


SHARE = 0.0  # practice like the test: flat lands too


def show(rows, ways) -> None:
    base = {r["land"]: r for r in rows if r["way"] == ways[0]}
    for w in ways:
        x = [r for r in rows if r["way"] == w and r["land"] in base]
        if not x:
            continue
        d = np.array([r["recoveries"] - base[r["land"]]["recoveries"] for r in x])
        n = np.array([r["new"] - base[r["land"]]["new"] for r in x])
        print(w, json.dumps({"lands": len(x), "recoveries": round(float(np.mean([r["recoveries"] for r in x])), 2), "against_first": [round(float(d.mean()), 2), round(float(d.std() / len(d) ** 0.5), 2)],
                             "new": round(float(np.mean([r["new"] for r in x])), 1), "new_against_first": [round(float(n.mean()), 1), round(float(n.std() / len(n) ** 0.5), 1)],
                             "climbs": round(float(np.mean([r["climbs"] for r in x])), 1), "again": [int(v) for v in np.sum([r["again"] for r in x], 0)], "burst": max(r["burst"] for r in x)}))  # fmt: skip


if __name__ == "__main__":
    ways, first, end, many, out = (
        sys.argv[1].split(","),
        int(sys.argv[2]),
        int(sys.argv[3]),
        int(sys.argv[4]),
        Path(sys.argv[5]),
    )
    work = int(sys.argv[7]) if "--work" in sys.argv else 4
    for w in ways:
        c.explorer("+".join(p for p in w.split("+") if p not in c.EYES) or "today")
    rows = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    lands = [s for s in range(first, end) if c.Climb(s).share > SHARE][:many]
    done = {(r["way"], r["land"]) for r in rows}
    jobs = [(w, s, c.MOST) for s in lands for w in ways if (w, s) not in done]
    with get_context("spawn").Pool(work) as pool, out.open("a") as f:
        for r in pool.imap_unordered(c.one, jobs):
            rows.append(r)
            f.write(json.dumps(r) + "\n")
            f.flush()
    show(rows, ways)
