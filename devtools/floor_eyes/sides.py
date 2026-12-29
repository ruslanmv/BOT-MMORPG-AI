"""Are the way eyes right 45 degrees to the left and right? Judged by what happened when she walked that way. Offline, second half of the runs.

FLOOR=folder with data/ and way_eyes.pt:   python devtools/floor_eyes/sides.py
"""

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_obstacles")]
F = Path(os.environ.get("FLOOR", ".dev-data/floor"))


def one(run):
    import torch
    from advice import Advice

    torch.set_num_threads(1)
    eyes, out = Advice(F / "way_eyes.pt"), []
    folder = F / "data" / "datasets_genshin_walk" / run
    for r in map(json.loads, (folder / "labels.jsonl").read_text().splitlines()):
        if (
            not r.get("keys")
            or r.get("way") is None
            or r.get("camera") is None
            or (r.get("walking_hud") or 0) < 0.55
        ):
            continue
        turn = (r["way"] - r["camera"] + 180) % 360 - 180
        side = min((-45, 0, 45), key=lambda s: abs(turn - s))
        if abs(turn - side) > 15 or not (
            r.get("stuck_2s") or (r.get("moved_2s") or 0) >= 1.5
        ):
            continue
        picture = cv2.imread(str(folder / r["frame"]))
        said = eyes.advice(picture) if picture is not None else None
        if said:
            w = said["ways"][side]
            out.append(
                (
                    run,
                    r["t"],
                    side,
                    bool(r["stuck_2s"]),
                    w["closed"],
                    bool(w["says_closed"]),
                )
            )
    return out


if __name__ == "__main__":
    from check_lines import auc, halves

    with ProcessPoolExecutor(4) as p:
        rows = [x for part in p.map(one, halves(F / "data")[1]) for x in part]
    for name, sides in (
        ("straight ahead", (0,)),
        ("left", (-45,)),
        ("right", (45,)),
        ("both sides", (-45, 45)),
    ):
        part = [r for r in rows if r[2] in sides]
        y, s, said = (np.array([r[i] for r in part]) for i in (3, 4, 5))
        print(
            f"{name}: {y.sum()} stuck, {(~y).sum()} walked on; AUC {auc(y, s):.3f}; found {said[y].mean():.2f}, false alarms {said[~y].mean():.2f}"
        )
