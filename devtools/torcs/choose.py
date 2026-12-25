"""Choose the driver to freeze: fast AND safe. Every candidate drives all practice and check tracks with a little more and
a little less cornering speed; an unsafe driver has accidents when its speed changes by 1-2 percent (dev only).

    .venv/bin/python devtools/torcs/choose.py NET.txt [NET.txt ...] --margins 0 -0.03 -0.06
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice as P
import torcs as T


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("nets", nargs="+")
    ap.add_argument("--margins", nargs="+", type=float, default=[0, -0.03, -0.06])
    ap.add_argument("--wobble", type=float, default=0.03, help="grip change tried around each margin (cornering speed changes by half of it)")  # fmt: skip
    ap.add_argument("--seeds", default="5001-5024", help="generated check tracks to drive as well")  # fmt: skip
    ap.add_argument("--save", help="write the chosen net here")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-"))
    P.make_tracks(range(lo, hi + 1))
    ref, stock = P.ref_times(), P.stock_times()
    tracks = [t for t in T.SPLIT["practice"] if t != "spring"] + T.SPLIT["check"]
    tracks += [t for t in (f"gen-{s}" for s in range(lo, hi + 1)) if t in ref]
    grips = sorted({round(m + w, 4) for m in a.margins for w in (-a.wobble, 0, a.wobble)})  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        jobs, keys = [], []
        for n in a.nets:
            x = np.loadtxt(n)
            for g in grips:
                y = x.copy()
                y[0] += g
                f = Path(tmp) / f"{Path(n).parent.name}-{Path(n).stem}{g:+.3f}.txt"
                np.savetxt(f, y, fmt="%.6g")
                for t in tracks:
                    jobs.append(lambda b, f=f, t=t: b.ours(t, f, 3))
                    keys.append((n, g, t))
        got = dict(zip(keys, T.many(jobs)))
    rows = []
    for n in a.nets:
        for m in a.margins:
            rs = [(got[(n, round(m + w, 4), t)], t) for w in (-a.wobble, 0, a.wobble) for t in tracks]  # fmt: skip
            own = [(got[(n, round(m, 4), t)], t) for t in tracks]
            rows.append({"net": n, "margin": m, "cost_around": round(float(np.mean([P.cost(r, ref[t], 3) for r, t in rs])), 4),
                         "cost": round(float(np.mean([P.cost(r, ref[t], 3) for r, t in own])), 4),
                         "worst": round(max(P.cost(r, ref[t], 3) for r, t in rs), 3),
                         "not_finished": sum(r["why"] != "finished" for r, _ in rs), "beats_3": round(sum(P.beaten(r, stock) >= 3 for r, _ in rs) / len(rs), 3),
                         "bad": sorted({t for r, t in rs if r["why"] != "finished"}), "accidents": sum(r["why"] != "finished" or r["damage"] > 300 for r, _ in rs), "races": len(rs)})  # fmt: skip
    rows.sort(key=lambda r: (r["not_finished"], r["cost_around"]))
    for r in rows:
        print(json.dumps(r))
    if a.save:
        x = np.loadtxt(rows[0]["net"])
        x[0] += rows[0]["margin"]
        np.savetxt(a.save, x, fmt="%.6g")
    return 0


if __name__ == "__main__":
    sys.exit(main())
