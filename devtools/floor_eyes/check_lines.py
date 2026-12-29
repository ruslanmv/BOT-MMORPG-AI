"""Do the dark lines of the small map tell that she will get stuck? Offline, on recorded runs. Rule: README.md.

python check_lines.py FOLDER first|second      (FOLDER: datasets_genshin_walk/<run>/labels.jsonl and game_sessions/<run>/recording/)
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_lines as ml  # noqa: E402

FARS = (4, 7, 11)  # map pixels ahead of her


def one_run(folder: str, run: str) -> list:
    labels = [
        json.loads(x)
        for x in (Path(folder) / "datasets_genshin_walk" / run / "labels.jsonl")
        .read_text()
        .splitlines()
    ]
    want = [
        r
        for r in labels
        if r.get("keys")
        and r.get("way") is not None
        and (r.get("walking_hud") or 0) >= 0.55
        and r.get("stuck_2s") is not None
        and r.get("at")
    ]
    if not want:
        return []
    t = np.array([r["t"] for r in want])
    seen, out, done = [], [], set()  # (time, place, lines) of the map pictures so far
    for f in sorted((Path(folder) / "game_sessions" / run / "recording").glob("*.npz")):
        z = np.load(f, allow_pickle=False)
        ends = np.r_[0, z["map_ends"]]
        for i, at in enumerate(z["t"]):
            k = int(np.abs(t - at).argmin())
            if abs(t[k] - at) > 0.15 or k in done or ends[i + 1] <= ends[i]:
                continue
            crop = cv2.imdecode(z["map"][ends[i] : ends[i + 1]], 1)
            if crop is None or crop.shape[:2] != (192, 192):
                continue
            done.add(k)
            r = want[k]
            pos = np.array(r["at"], float)
            # the newest earlier picture taken from far enough away that her arrow does not hide this place
            old = next(((p, g) for _, p, g in reversed(seen) if 20 <= np.hypot(*(pos - p)) <= 60), None)  # fmt: skip
            line = ml.lines(crop)
            seen = (seen + [(t[k], pos, line)])[-600:]
            if old is None:
                continue
            d = pos - old[0]
            out.append({"run": run, "t": float(t[k]), "stuck": bool(r["stuck_2s"]), "moved": r.get("moved_2s"),
                        "s": [ml.ahead(old[1], r["way"], 0, far, at=d) for far in FARS], "back": ml.ahead(old[1], r["way"] + 180, 0, 7, at=d)})  # fmt: skip
    return out


def auc(y, s) -> float:
    y, s = np.asarray(y, bool), np.asarray(s, float)
    if y.all() or not y.any():
        return float("nan")
    _, inv, n = np.unique(s, return_inverse=True, return_counts=True)
    rank = (np.cumsum(n) - (n - 1) / 2)[inv]
    return float((rank[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum()))


def halves(folder: str) -> tuple:
    runs = sorted(
        p.parent.name
        for p in (Path(folder) / "datasets_genshin_walk").glob("*/labels.jsonl")
    )
    runs = [
        r
        for r in runs
        if any((Path(folder) / "game_sessions" / r / "recording").glob("*.npz"))
    ]
    return runs[: len(runs) // 2], runs[len(runs) // 2 :]


def main(folder, half) -> None:
    runs = halves(folder)[half == "second"]
    with ProcessPoolExecutor(3) as p:
        rows = [r for part in p.map(one_run, [folder] * len(runs), runs) for r in part]
    y = np.array([r["stuck"] for r in rows])
    s = np.array([r["s"] for r in rows])
    name = np.array([r["run"] for r in rows])
    print(f"{half} half: {len(runs)} runs, {len(rows)} moments, {y.sum()} stuck soon")
    draw = np.random.default_rng(0)
    for i, far in enumerate(FARS):
        lows = []
        for _ in range(500):
            pick = np.concatenate(
                [np.flatnonzero(name == r) for r in draw.choice(runs, len(runs))]
            )
            lows.append(auc(y[pick], s[pick, i]))
        found = {
            f"{fa:.0%}": round(
                float((s[y, i] > np.quantile(s[~y, i], 1 - fa)).mean()), 2
            )
            for fa in (0.05, 0.1, 0.15, 0.3)
        }
        print(
            f"far {far}: AUC {auc(y, s[:, i]):.3f} (95 % {np.nanpercentile(lows, 2.5):.3f} to {np.nanpercentile(lows, 97.5):.3f}), found at false alarms {found}, limit at 15 %: {np.quantile(s[~y, i], 0.85):.3f}"
        )
    print("behind her, for comparison:", round(auc(y, [r["back"] for r in rows]), 3))
    json.dump(rows, open(Path(folder) / f"lines_{half}.json", "w"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
