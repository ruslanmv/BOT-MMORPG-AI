"""Student 1, walking: the small network that passed in Veloren (devtools/veloren/picture_lesson.py), taught by our explorer's own
Genshin runs (the owner's teacher -> student plan, 2026-12-28). Offline, on the GPU when there is one; presses no key, publishes nothing.

    python devtools/learning_lab/student_walk.py --data .dev-data/datasets/genshin-walk --out .dev-data/learning-lab/student-walk-1

Input: the dataset of learning_lab/video_features.py (frames + labels per run). The network sees the picture now and half a second
before (160 x 90) and learns three things from the teacher: hold W, jump, and how much the camera turns in the next half second.
Only good teacher moments are learned: walking screen (walking_hud >= 0.55) and not stuck at a wall within 2.5 s (stuck_2s), so the
student does not copy the teacher's mistakes. Every fifth run is never learned from; the numbers come from those runs only.
What the numbers mean: how well it predicts the teacher on runs it did not see, next to never turning. They do not show it can walk.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0] / "veloren"), str(HERE.parents[0] / "windows_pc")]


def lines(f: Path) -> list:
    return [
        json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def turn_of(rows: list, i: int) -> float:
    """Degrees the camera turns until the next picture (half a second), wrapped to -180..180."""
    if (
        i + 1 >= len(rows)
        or rows[i].get("camera") is None
        or rows[i + 1].get("camera") is None
    ):
        return 0.0
    return float((rows[i + 1]["camera"] - rows[i]["camera"] + 180) % 360 - 180)


def prepare(data: Path, out: Path) -> tuple:
    import picture_lesson as le

    out.mkdir(parents=True, exist_ok=True)
    runs = sorted(d for d in data.iterdir() if (d / "labels.jsonl").exists())
    found, dropped = [], 0  # (run number, moments with the turn still in degrees)
    for k, d in enumerate(runs):
        rows = lines(d / "labels.jsonl")
        keep = []
        for i, r in enumerate(rows):
            good = (r.get("walking_hud") or 0) >= 0.55 and not r.get("stuck_2s")
            if not good:
                dropped += 1
                continue
            im = cv2.imread(str(d / r["frame"]))
            if im is None:
                continue
            pic = cv2.resize(
                cv2.cvtColor(im, cv2.COLOR_BGR2RGB),
                (160, 90),
                interpolation=cv2.INTER_AREA,
            )
            keys = str(r.get("keys") or "")
            keep.append(
                (
                    pic,
                    int(round(r["t"] * 10)),
                    "w" in keys.split("+"),
                    "space" in keys,
                    turn_of(rows, i),
                )
            )
        if len(keep) >= 20:
            found.append((k, keep))
    # the scale comes from the runs that are learned from only: train() keeps every fifth file aside (ChatGPT's review)
    learned = [
        abs(x[4]) for n, (_, keep) in enumerate(found) if n % 5 != 4 for x in keep
    ]
    scale = float(max(np.percentile(learned, 99), 1.0)) if learned else 1.0
    files, kept, still = [], 0, []
    for n, (k, keep) in enumerate(found):
        keep = [
            (p, t, w, j, float(np.clip(deg / scale, -1, 1))) for p, t, w, j, deg in keep
        ]
        f = out / f"run{k:03}.npz"
        le.save_run(f, keep)
        files.append(f)
        kept += len(keep)
        if n % 5 == 4:
            still += [abs(x[4]) for x in keep]
    facts = {"runs": len(files), "pictures_kept": kept, "pictures_dropped_bad_teacher": dropped, "turn_scale_deg": round(scale, 1),
             "turn_error_never_turning": round(float(np.mean(still)), 3) if still else None}  # fmt: skip
    return files, facts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=12)
    a = ap.parse_args(argv)
    import gentle
    import picture_lesson as le

    gentle.begin("student 1: walking, taught by the explorer's Genshin runs")
    files, facts = prepare(a.data, a.out / "pieces")
    if len(files) < 5:
        raise SystemExit(f"too few runs for a fair test: {len(files)}")
    res = le.train(files, a.out / "student_walk.pt", a.epochs)
    report = {**facts, "pictures_seen": res["pictures"], **res["last"],
              "better_than_never_turning": facts["turn_error_never_turning"] is not None and res["last"]["turn_error"] < facts["turn_error_never_turning"]}  # fmt: skip
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
