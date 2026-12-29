"""Are the way eyes right about real walks? Judged by what happened: she walked on, or she got stuck. No person has to look at pictures.
Offline, no game, no keys. The pictures stay on this PC; only numbers are written.

    python devtools/outdoor_obstacles/walked.py --weights .dev-data/outdoor_obstacles/way_eyes.pt --walks .dev-data/datasets/genshin-walk --after explore-1228130000

``--walks``: folders of devtools/learning_lab/video_features.py. ``--after``: only runs recorded later than this name, so after these weights were trained.
A pass writes walked.json beside the weights; ``drive_explore.eyes_approved`` takes it in place of the two times 100 looked-at pictures
(the owner, 2026-12-29). RULE, for the way straight ahead and for the two sides each: at least FOUND of the stuck moments called closed,
at most FALSE of the good ones, and at least NEED stuck moments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
FOUND, FALSE = 0.60, 0.15
NEED = {"straight ahead": 100, "45 degrees left and right": 25}


def moments(folder: Path) -> list:
    """(picture, side, stuck) of the moments when she walked within 15 degrees of a way the eyes judge."""
    out = []
    for r in map(json.loads, (folder / "labels.jsonl").read_text(encoding="utf-8").splitlines()):  # fmt: skip
        if not r.get("keys") or r.get("way") is None or r.get("camera") is None or (r.get("walking_hud") or 0) < 0.55:  # fmt: skip
            continue
        turn = (r["way"] - r["camera"] + 180) % 360 - 180
        side = min((-45, 0, 45), key=lambda s: abs(turn - s))
        stuck = bool(r.get("stuck_2s"))
        if abs(turn - side) <= 15 and (stuck or (r.get("moved_2s") or 0) >= 1.5):
            out.append((folder / r["frame"], side, stuck))
    return out


def one(job) -> list:
    import torch
    from advice import Advice

    weights, folder = job
    torch.set_num_threads(1)
    eyes, out = Advice(weights), []
    for path, side, stuck in moments(Path(folder)):
        picture = cv2.imread(str(path))
        said = eyes.advice(picture) if picture is not None else None
        if said:
            out.append((side, stuck, bool(said["ways"][side]["says_closed"])))
    return out


def judge(rows) -> dict:
    """``rows``: (side, stuck, called closed)."""
    out = {}
    for name, sides in (("straight ahead", (0,)), ("45 degrees left and right", (-45, 45))):  # fmt: skip
        part = np.array([r[1:] for r in rows if r[0] in sides], bool).reshape(-1, 2)
        stuck, said = part[:, 0], part[:, 1]
        n = {"stuck": int(stuck.sum()), "walked_on": int((~stuck).sum())}
        found, false = (float(said[m].mean()) if m.any() else None for m in (stuck, ~stuck))  # fmt: skip
        ok = n["stuck"] >= NEED[name] and n["walked_on"] >= 100 and found >= FOUND and false <= FALSE  # fmt: skip
        out[name] = n | {"found": found, "false_alarms": false, "pass": bool(ok)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--walks", type=Path, required=True)
    ap.add_argument("--after", required=True, metavar="RUN")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    folders = sorted(f.parent for f in a.walks.glob("*/labels.jsonl") if f.parent.name > a.after)  # fmt: skip
    if not folders:
        raise SystemExit(f"no walk in {a.walks} is newer than {a.after}")
    with ProcessPoolExecutor(a.workers) as p:
        rows = [r for part in p.map(one, [(a.weights, f) for f in folders]) for r in part]  # fmt: skip
    ways = judge(rows)
    r = {"pass": all(w["pass"] for w in ways.values()), "sha256": hashlib.sha256(a.weights.read_bytes()).hexdigest(), "after": a.after, "walks": len(folders), "ways": ways}  # fmt: skip
    (a.weights.parent / "walked.json").write_text(json.dumps(r, indent=1), encoding="utf-8")  # fmt: skip
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
