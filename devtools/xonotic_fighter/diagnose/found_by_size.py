"""Which fighters do the eyes find, by size on screen, and how many false alarms? (clips2 format)

    python devtools/xonotic_fighter/diagnose/found_by_size.py <clip.npz> <picture age in seconds>   # XON_EYES = weights

A measuring script kept as it was used on 2026-12-26 (see README.md here); run it from the repository root.
"""

# ruff: noqa
import os, sys, numpy as np, torch

torch.set_num_threads(2)
from devtools.xonotic_fighter.temporal import learn as l
from devtools.xonotic_fighter.temporal.vision import ArenaVision
from pathlib import Path

f = Path(sys.argv[1])
net = ArenaVision().eval()
net.load_state_dict(
    torch.load(
        os.environ.get("XON_EYES", "H:/botmmo/xonotic-models/temporal2/spatial.pt"),
        map_location="cpu",
        weights_only=True,
    )
)
c = l.align(l.one(f), float(sys.argv[2]))
r = c["rows"]
mo = l.motion(r)
H = []
FP = []
np.random.seed(0)
for i in range(len(r)):
    if not r[i, 5]:
        continue
    b = [x for x in c["boxes"][i] if x[5] - x[3] >= 0.03]
    if not b and i % 4:
        continue
    x = (
        torch.from_numpy(c["pictures"][i].copy()).permute(2, 0, 1)[None].float() / 127.5
        - 1
    )
    with torch.inference_mode():
        o = net(x, torch.from_numpy(mo[i : i + 1]), None, temporal=False)
    d = [
        q
        for q in l.decode(o.local[0], own_team=int(r[i, 4])) or []
        if q.confidence > 0.2
    ]
    used = set()
    for s, _, a, t, e, bo in b:
        m = [
            (q.confidence, k)
            for k, q in enumerate(d)
            if a - 0.02 < q.x < e + 0.02 and t - 0.03 < q.y < bo + 0.03
        ]
        im = c["pictures"][i][
            int(t * 180) : int(bo * 180) + 1, int(a * 320) : int(e * 320) + 1
        ].astype(int)
        own = 0 if s == 0 else 2
        col = (im[..., own] - np.maximum(im[..., 1], im[..., 2 - own]) > 40).mean()
        H.append((bo - t, max(m)[0] if m else 0, col, int(s != r[i, 4])))
        used |= {k for _, k in m}
    w = 1 if b else 4
    FP += [
        (q.confidence, q.h, w, i, round(q.x, 2), round(q.y, 2))
        for k, q in enumerate(d)
        if k not in used
    ]
H = np.array(H).reshape(-1, 4)
print(f.stem, "fighters", len(H))
for a, b_ in ((0.03, 0.05), (0.05, 0.08), (0.08, 0.15), (0.15, 1)):
    s = (H[:, 0] >= a) & (H[:, 0] < b_)
    if s.sum():
        print(
            f"   height {a}-{b_}: n={s.sum()} found@.5 {np.mean(H[s, 1] > 0.5):.0%} @.3 {np.mean(H[s, 1] > 0.3):.0%} | team colour visible {np.mean(H[s, 2] > 0.05):.0%}; found of visible {np.mean(H[s & (H[:, 2] > 0.05), 1] > 0.5) if (s & (H[:, 2] > 0.05)).any() else 0:.0%}"
        )
print(
    "   false @.5",
    sum(q[2] for q in FP if q[0] > 0.5),
    "@.8",
    sum(q[2] for q in FP if q[0] > 0.8),
    "heights",
    np.round(np.quantile([q[1] for q in FP if q[0] > 0.5] or [0], [0.1, 0.5, 0.9]), 3),
    "where",
    [q[3:] for q in FP if q[0] > 0.6][
        :: max(1, len([q for q in FP if q[0] > 0.6]) // 6)
    ][:7],
)
