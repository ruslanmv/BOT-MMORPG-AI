"""How much does the game really turn for the turn we ask? Asked turns against the game's own log. (first clip format)

    python devtools/xonotic_fighter/diagnose/turn_from_game_log.py   # XON_CLIPS = folder

A measuring script kept as it was used on 2026-12-26 (see README.md here); run it from the repository root.
"""

# ruff: noqa
import os, numpy as np, json, glob, re

for part, clip in (("learn", "afterslime-red-4"), ("practice", "glowplant-blue-6")):
    D = (
        os.environ.get("XON_CLIPS", "E:/botmmo-data/xonotic-fighter/clips/")
        + part
        + "/"
    )
    with np.load(D + clip + ".npz", allow_pickle=False) as z:
        r, b = z["rows"], json.loads(str(z["boxes"]))
    L = {}
    for l in (
        open(D + "match/game.log", "rb")
        .read()
        .replace(b"\0", b"")
        .decode(errors="ignore")
        .splitlines()
    ):
        if l.startswith("BM "):
            p = l.split()
            try:
                L[round(float(p[1]), 3)] = (float(p[10]), float(p[9]))
            except Exception:
                pass
    print(clip, "BM lines", len(L), "sample", next(iter(L.items())))
    T = np.array(sorted(L))
    V = np.array([L[t][0] for t in T])
    idx = np.array([np.argmin(abs(T - t)) for t in r[:, 1]])
    ok = abs(T[idx] - r[:, 1]) < 0.006
    v = V[idx]
    print("matched", ok.mean())
    d = (v[:-1] - v[1:] + 180) % 360 - 180  # right positive, from i-1 to i
    for name, sel in (
        ("no fighter", [i for i in range(3, len(r)) if not b[i] and not b[i - 1]]),
        ("fighter", [i for i in range(3, len(r)) if b[i] and b[i - 1]]),
    ):
        sel = [
            i
            for i in sel
            if ok[i - 3 : i + 1].all()
            and (r[i - 2 : i + 1, 3] == 0).all()
            and 0.02 < r[i, 0] - r[i - 1, 0] < 0.3
        ]
        real = np.array([r[i, 0] - r[i - 1, 0] for i in sel])
        A = np.stack([r[np.array(sel) - k, 6] * real for k in range(3)], 1)
        Y = d[np.array(sel) - 1]
        c = np.linalg.lstsq(A, Y, rcond=None)[0]
        e = abs(Y - A @ c)
        print(
            "  ",
            name,
            len(sel),
            "newest/previous/older",
            np.round(c, 2),
            "sum",
            round(c.sum(), 2),
            "error median/p90",
            np.round(np.quantile(e, [0.5, 0.9]), 2),
            "asked |yaw|",
            np.round(np.quantile(abs(r[sel, 6]), [0.5, 0.9])),
        )
        i = [k for k in sel if abs(r[k, 6]) > 30][60:66]
        print(
            "   asked",
            np.round(r[i, 6]).tolist(),
            "real turn/s",
            np.round([d[k - 1] / (r[k, 0] - r[k - 1, 0]) for k in i]).tolist(),
        )
