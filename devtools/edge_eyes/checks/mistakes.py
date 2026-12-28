"""Where are the edge eyes wrong, and is the label right? For CHOOSING worlds only: whoever looks at test worlds has used them up.

    python devtools/edge_eyes/checks/mistakes.py --weights edge.pt --data <pictures> --worlds 66041-66050 --sheet mistakes.png

Prints: found and false alarms for several limits, by distance, way and world; the ground around the worst misses (ahead is up, 0 = her feet, from the kept heights);
how many false alarms have a real drop close beside them. The sheet shows missed close edges and false alarms.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import edge_net as n  # noqa: E402
import luanti_edges as e  # noqa: E402


def cell(high, x: float, z: float) -> float:
    i, j = math.floor(x + 0.5), math.floor(z + 0.5)
    return high[j, i] if 0 <= i < high.shape[1] and 0 <= j < high.shape[0] else math.nan


def around(high, r: dict) -> str:
    """5 metres ahead to 2 behind, 4 to each side, turned the way she looks."""
    s, c, here = math.sin(r["yaw"]), math.cos(r["yaw"]), high[r["z"], r["x"]]
    lines = []
    for a in range(5, -3, -1):
        v = [cell(high, r["x"] - s * a + c * b, r["z"] + c * a + s * b) - here for b in range(-4, 5)]  # fmt: skip
        lines.append(" ".join("   ?" if math.isnan(q) else f"{q:4.0f}" for q in v))
    return "\n".join(lines)


def drop(high, r: dict, way: float, reach: float = 6, aside: float = 20) -> float:
    """The deepest ground within ``reach`` metres and ``aside`` degrees of that way, in metres below her."""
    best, here = 0.0, high[r["z"], r["x"]]
    for off in (-aside, -aside / 2, 0, aside / 2, aside):
        t = r["yaw"] - math.radians(way + off)
        for s in np.arange(0.5, reach, e.STEP):
            h = cell(high, r["x"] - math.sin(t) * s, r["z"] + math.cos(t) * s)
            if math.isnan(h):
                break
            best = max(best, here - h)
    return best


def main() -> None:
    import cv2

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--weights", "--data", "--worlds"):
        ap.add_argument(name, required=True)
    ap.add_argument("--sheet", default="")
    a = ap.parse_args()
    m, d = n.load(a.weights)
    x, y, far, at = n.read(a.data, a.worlds)
    rows = [json.loads(line) for w in dict.fromkeys(at.tolist()) for line in (Path(a.data) / str(w) / "views.jsonl").read_text().splitlines()]  # fmt: skip
    p, limit, lands = n.judge(m, x), d["limit"], {}

    def land(i):
        key = (int(at[i]), rows[i]["place"])
        if key not in lands:
            f = np.load(Path(a.data) / str(key[0]) / f"ground_{key[1]}.npz")
            lands[key] = np.where(f["water"], 0.0, f["high"])
        return lands[key]

    print("its own limit", round(limit, 3), n.numbers(p, y, far, limit))
    for alarms in (0.08, 0.07, 0.06, 0.05):
        print("aimed at", alarms, n.numbers(p, y, far, float(np.quantile(p[y == 0], 1 - alarms))))  # fmt: skip
    for k in range(6):
        q = (y == 1) & (far > k) & (far <= k + 1)
        if q.any():
            print(f"{k}-{k + 1} m: {q.sum()} edges, found {(p[q] > limit).mean():.2f}")
    for k, w in enumerate(e.WAYS):
        print(f"way {w}: found {(p[:, k][y[:, k] == 1] > limit).mean():.2f}, alarms {(p[:, k][y[:, k] == 0] > limit).mean():.2f}")  # fmt: skip
    for w in np.unique(at):
        q, r = p[at == w], y[at == w]
        print(w, "edges", (r == 1).sum(), "found", round(float((q[r == 1] > limit).mean()), 2) if (r == 1).any() else "-", "alarms", round(float((q[r == 0] > limit).mean()), 3))  # fmt: skip
    missed = sorted(np.argwhere((y == 1) & (p <= limit) & (far <= n.CLOSE)).tolist(), key=lambda t: p[t[0], t[1]])  # fmt: skip
    for i, k in missed[:6]:
        print(f"\n{at[i]} {rows[i]['file']} way {e.WAYS[k]} said {p[i, k]:.2f}", rows[i]["ways"])  # fmt: skip
        print(around(land(i), rows[i]))
    alarms = np.argwhere((y == 0) & (p > limit))
    for name, some in (("\nfalse alarms", alarms), ("quiet ways", np.argwhere((y == 0) & (p <= limit))[::6])):  # fmt: skip
        v = np.array([drop(land(i), rows[i], e.WAYS[k]) for i, k in some])
        print(f"{name}: {len(v)}, ground {e.DROP:g} m lower within 6 m and 20 degrees: {(v >= e.DROP).mean():.2f}")  # fmt: skip
    if a.sheet:
        dice, tiles = np.random.default_rng(1), []
        for word, some, count in (("MISSED", np.array(missed), 12), ("ALARM", alarms, 8)):  # fmt: skip
            for i, k in dice.permutation(some)[:count] if len(some) else []:
                im = cv2.imread(str(Path(a.data) / str(at[i]) / rows[i]["file"]))
                im = cv2.resize(im, (320, 180))
                cv2.putText(im, f"{word} {e.WAYS[k]} {far[i, k]:g}m {p[i, k]:.2f}", (4, 14), 0, 0.42, (0, 255, 255))  # fmt: skip
                tiles.append(im)
        tiles += [np.zeros((180, 320, 3), np.uint8)] * (-len(tiles) % 4)
        cv2.imwrite(a.sheet, np.vstack([np.hstack(tiles[i : i + 4]) for i in range(0, len(tiles), 4)]))  # fmt: skip


if __name__ == "__main__":
    main()
