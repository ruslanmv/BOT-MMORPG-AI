"""Do the labelled boxes sit on the fighter while the player turns fast? (first clip format, folder `clips`)

    python devtools/xonotic_fighter/diagnose/boxes_in_turns.py <name> <picture age> <part/clip.npz>   # XON_CLIPS = folder

A measuring script kept as it was used on 2026-12-26 (see README.md here); run it from the repository root.
"""

# ruff: noqa
import os, numpy as np, json, sys

sys.path.insert(0, ".")
from devtools.xonotic_fighter.temporal import learn as l

D = os.environ.get("XON_CLIPS", "E:/botmmo-data/xonotic-fighter/clips/")
name, age, f = sys.argv[1], float(sys.argv[2]), sys.argv[3]
z = np.load(D + f, allow_pickle=False)
p, r, b = z["pictures"], z["rows"], json.loads(str(z["boxes"]))
out = {}
drop = [0, 0, 0]
for i in range(5, len(p)):
    if r[i, 3] != 0:
        continue
    bx = l.boxes_at(r, b, r[i, 0] - age)
    if b[i]:
        drop[0] += 1
        drop[1] += bx is None
    if not bx:
        continue
    turn = np.abs(r[max(0, i - 3) : i + 1, 6:8]).max()
    k = 0 if turn <= 20 else 1 if turn <= 60 else 2 if turn <= 120 else 3
    im = p[i].astype(np.int16)
    for side, _, x, t, ri, bo in bx:
        if not 0.06 < bo - t < 0.6 or x <= 0.02 or ri >= 0.98:
            continue
        own = 0 if side == 0 else 2
        hit = im[..., own] - np.maximum(im[..., 1], im[..., 2 - own]) > 50
        y = slice(int(t * 180), int(bo * 180) + 1)
        X = np.arange(320)
        col = hit[y].sum(0)
        q = (ri - x) * 320 * 2.5
        c = (x + ri) * 160
        near = (X > c - q) & (X < c + q)
        if col[near].sum() < 6:
            out.setdefault(k, []).append(None)
            continue
        off = (X[near] * col[near]).sum() / col[
            near
        ].sum() - c  # middle of the colour, in pixels beside the box middle
        out.setdefault(k, []).append(
            abs(off) / max(4, (ri - x) * 160)
        )  # in half widths: <1 = inside
s = f"{f} age {age} live-with-box {drop[0]} unknown {drop[1]}"
for k, n in enumerate(("<20", "<60", "<120", ">120")):
    v = out.get(k, [])
    w = [x for x in v if x is not None]
    s += f" | {n}/s n={len(v)} colour {len(w)} median {np.median(w) if w else -1:.2f} inside {np.mean(np.array(w) < 1) if w else 0:.0%}"
print(s)
