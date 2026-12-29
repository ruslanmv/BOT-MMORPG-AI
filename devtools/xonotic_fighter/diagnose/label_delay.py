"""How old is the picture compared with its labels, clip by clip, and does the player swing? (first clip format)

    python devtools/xonotic_fighter/diagnose/label_delay.py <part/clip.npz>   # XON_CLIPS = folder

A measuring script kept as it was used on 2026-12-26 (see README.md here); run it from the repository root.
"""

# ruff: noqa
import os, numpy as np, json, sys

sys.path.insert(0, ".")
from devtools.xonotic_fighter.temporal import learn as l

D = os.environ.get("XON_CLIPS", "E:/botmmo-data/xonotic-fighter/clips/")
f = sys.argv[1]
z = np.load(D + f, allow_pickle=False)
p, r, b = z["pictures"], z["rows"], json.loads(str(z["boxes"]))
ds = np.arange(0, 0.33, 0.0125)
best = []
res = []
X = np.arange(320)


def fit(im, bx):
    s = []
    for side, _, x, t, ri, bo in bx:
        if not 0.05 < bo - t < 0.7:
            continue
        own = 0 if side == 0 else 2
        hit = im[..., own] - np.maximum(im[..., 1], im[..., 2 - own]) > 50
        y = slice(max(0, int(t * 180)), int(bo * 180) + 1)
        col = hit[y].sum(0)
        a, c = max(0, int(x * 320)), min(320, int(ri * 320) + 1)
        if c - a < 2:
            continue
        w = c - a
        ins = col[a:c].sum()
        L = col[max(0, a - w) : a].sum()
        R = col[c : c + w].sum()
        s.append((ins - L - R) / (w * (bo - t) * 180))
    return np.mean(s) if s else None


n = 0
for i in range(5, len(p)):
    if r[i, 3] != 0 or not b[i]:
        continue
    im = p[i].astype(np.int16)
    v = []
    for d in ds:
        bx = l.boxes_at(r, b, r[i, 0] - d)
        q = fit(im, bx) if bx else None
        v.append(-9 if q is None else q)
    n += 1
    k = int(np.argmax(v))
    if v[k] > 0.12:
        best.append(ds[k])
fl = []
for i in range(1, len(p)):
    if (
        r[i, 3] == 0
        and b[i]
        and b[i - 1]
        and abs(r[i, 6]) > 40
        and abs(r[i - 1, 6]) > 40
    ):
        fl.append(r[i, 6] * r[i - 1, 6] < 0)
h = np.histogram(best, bins=np.arange(0, 0.36, 0.05))[0]
print(
    f,
    "live with box",
    n,
    "clear",
    len(best),
    "delay q10/50/90",
    np.round(np.quantile(best, [0.1, 0.5, 0.9]), 3) if best else None,
    "hist/50ms",
    h.tolist(),
    "| turn sign flips",
    f"{np.mean(fl):.0%} of {len(fl)}",
    "|yaw| median",
    round(float(np.median(np.abs(r[[i for i in range(len(b)) if b[i]], 6]))), 0),
)
