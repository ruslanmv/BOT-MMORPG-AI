"""Before the freeze: would these drivers pass the v2 rule on many check tracks? Counts per track, no averages (dev only).

.venv/bin/python devtools/torcs/verify.py 5125-5224 NET.txt[:margin] ...
"""

import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import practice as P
import torcs as T

lo, hi = map(int, sys.argv[1].split("-"))
P.make_tracks(range(lo, hi + 1))
ref, stock = P.ref_times(), P.stock_times()
tracks = [t for t in (f"gen-{s}" for s in range(lo, hi + 1)) if t in ref]
with tempfile.TemporaryDirectory() as tmp:
    nets = [None]
    for i, a in enumerate(sys.argv[2:]):
        f, _, m = a.partition(":")
        x = np.loadtxt(f)
        x[0] += float(m or 0)
        nets.append(Path(tmp) / f"{i}.txt")
        np.savetxt(nets[-1], x, fmt="%.6g")
    rs = T.many([lambda b, n=n, t=t: b.ours(t, n, 3) for n in nets for t in tracks])
k = len(tracks)
zero = rs[:k]
for i, name in enumerate(["before practice", *sys.argv[2:]]):
    x = rs[i * k : (i + 1) * k]
    slow = [r["track"] for r, z in zip(x, zero) if z["why"] == "finished" and not (r["why"] == "finished" and r["time"] < z["time"])]  # fmt: skip
    print(f"{name}: tracks {k}, not finished {[r['track'] for r in x if r['why'] != 'finished']}, beats 3 of 4 on {sum(P.beaten(r, stock) >= 3 for r in x)},",
          f"not faster than before practice {slow if i else '-'}, accidents {sum(r.get('damage', 0) > 300 for r in x)}, mean vs inferno {np.mean([r['time'] / ref[r['track']] for r in x if r['why'] == 'finished']):.3f}")  # fmt: skip
