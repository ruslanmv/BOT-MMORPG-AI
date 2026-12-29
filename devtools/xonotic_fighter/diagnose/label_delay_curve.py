"""The same question for every learn clip: how well the team colour fits the box at each delay. (first clip format)

    python devtools/xonotic_fighter/diagnose/label_delay_curve.py   # XON_CLIPS = folder

A measuring script kept as it was used on 2026-12-26 (see README.md here); run it from the repository root.
"""

# ruff: noqa
import os, numpy as np, json, glob, sys

D = (
    os.environ.get(
        "XON_CLIPS",
        os.environ.get("XON_CLIPS", "E:/botmmo-data/xonotic-fighter/clips/"),
    )
    + "learn/"
)


def boxes_at(r, b, t, j0):
    # labels around time t, joined by player
    j = np.searchsorted(r[:, 0], t)
    if j <= 0 or j >= len(r):
        return []
    a, c = r[j - 1, 0], r[j, 0]
    if c - a > 0.25:
        return []
    w = (t - a) / (c - a)
    A = {x[1]: x for x in b[j - 1]}
    C = {x[1]: x for x in b[j]}
    return [
        [A[k][0], *[(1 - w) * A[k][i] + w * C[k][i] for i in range(2, 6)]]
        for k in A
        if k in C
    ]


for f in sorted(glob.glob(D + "*.npz")):
    z = np.load(f, allow_pickle=False)
    p, r, b = z["pictures"], z["rows"], json.loads(str(z["boxes"]))
    live = r[:, 3] == 0
    use = [i for i in range(4, len(p)) if b[i] and live[max(0, i - 4) : i + 1].all()]
    res = {}
    for lag in np.arange(-0.05, 0.36, 0.025):
        s = []
        for i in use:
            im = p[i].astype(np.int16)
            for side, l, t, ri, bo in boxes_at(r, b, r[i, 0] - lag, i):
                if not 0.08 < bo - t < 0.6 or l <= 0 or ri >= 1:
                    continue
                col = (
                    (im[:, :, 0] - np.maximum(im[:, :, 1], im[:, :, 2]) > 60)
                    if side == 0
                    else (im[:, :, 2] - np.maximum(im[:, :, 0], im[:, :, 1]) > 60)
                )
                w = ri - l
                y0, y1 = int(t * 180), int(bo * 180) + 1
                x0, x1 = int(l * 320), int(ri * 320) + 1
                q = int(1.5 * w * 320) + 1
                ins = col[y0:y1, x0:x1].mean()
                ring = (
                    np.concatenate(
                        [
                            col[y0:y1, max(0, x0 - q) : x0].ravel(),
                            col[y0:y1, x1 : x1 + q].ravel(),
                        ]
                    ).mean()
                    if x0 > 0
                    else 0
                )
                s.append(ins - ring)
        if s:
            res[round(float(lag), 3)] = (round(float(np.mean(s)), 3), len(s))
    best = max(res, key=lambda k: res[k][0])
    print(
        f[-24:-4],
        "best delay",
        best,
        res[best],
        "at 0:",
        res.get(0.0),
        "| curve",
        [res[k][0] for k in res][::2],
    )
