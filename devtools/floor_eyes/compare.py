"""The floor eyes and the way eyes the explorer already has, on exactly the same moments. Offline.

FLOOR=folder with data/, c2.npz (feet.py cells), head.pt and way_eyes.pt:   python devtools/floor_eyes/compare.py
"""

import sys
import cv2
import numpy as np
import json
import os
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = ["devtools/floor_eyes", "devtools/outdoor_obstacles"]

F = os.environ.get("FLOOR", ".dev-data/floor") + "/"


def one(r):
    import torch
    import feet

    torch.set_num_threads(1)
    from advice import Advice

    e = Advice(F + "way_eyes.pt")
    o = []
    for f, _, s, t in feet.moments(F + "data", r):
        if s is None or not f.exists():
            continue
        p = cv2.imread(str(f))
        a = e.advice(p) if p is not None else None
        if a:
            w = a["ways"]
            w = {int(k): v for k, v in w.items()}
            o.append((r, t, int(s), w[0]["closed"], int(w[0]["says_closed"])))
    return o


if __name__ == "__main__":
    import feet

    runs = feet.halves(F + "data")[1]
    with ProcessPoolExecutor(4) as p:
        L = [x for q in p.map(one, runs) for x in q]
    json.dump(L, open(F + "old.json", "w"))
    old = {(r, round(t, 2)): (q, shut) for r, t, s, q, shut in L}
    d = dict(np.load(F + "c2.npz"))
    h, k = feet.load(F + "head.pt")
    _, c = feet.scores(h, d)
    i = [
        j
        for j in range(len(c))
        if d["stuck"][j] >= 0 and (d["run"][j], round(float(d["t"][j]), 2)) in old
    ]
    y = d["stuck"][i] == 1
    n = c[i]
    q = np.array([old[(d["run"][j], round(float(d["t"][j]), 2))][0] for j in i])
    said = np.array([old[(d["run"][j], round(float(d["t"][j]), 2))][1] for j in i])
    R = d["run"][i]
    t = d["t"][i]
    first = np.array(
        [
            v and not (y & (R == r) & (t < u) & (t > u - 2.1)).any()
            for v, r, u in zip(y, R, t)
        ]
    )
    print(len(i), "same moments")
    for nm, s in (
        ("floor eyes", n),
        ("way eyes now", q),
        ("both, mean of ranks", np.argsort(np.argsort(n)) + np.argsort(np.argsort(q))),
    ):
        z = ~y
        print(
            nm,
            "AUC %.3f, first moments %.3f, found first at 15%% false %.2f"
            % (
                feet.auc(y, s),
                feet.auc(
                    np.r_[np.ones(first.sum()), np.zeros(z.sum())] == 1,
                    np.r_[s[first], s[z]],
                ),
                (s[first] > np.quantile(s[z], 0.85)).mean(),
            ),
        )
    print(
        "way eyes own limit: found",
        said[y].mean(),
        "first",
        said[first].mean(),
        "false",
        said[~y].mean(),
    )
