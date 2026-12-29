"""Pre-train the small walking network on public Minecraft gameplay (MineRL BASALT FindCave, MIT per its authors), for the owner's
"generalist first, then adapt" test (docs/learning-lab/generalist-pretraining-analysis.md). Offline, GPU; nothing is published.

    python devtools/learning_lab/basalt_walk.py --data H:/botmmo/basalt/FindCave --out .dev-data/learning-lab/basalt-walk-1

Each recording: an MP4 (20 frames a second) and a JSONL line per tick (keys, mouse dx/dy, isGuiOpen). Taken 10 times a second at
160 x 90, the same network and lesson format as devtools/veloren/picture_lesson.py (picture now + half a second before): W held,
jump (space), and the camera's turn over the next half second (sum of mouse dx, scaled by the 99th percentile of the LEARNED
recordings). Ticks with a menu open are left out. Every fifth recording is never learned from (the numbers come from those).
Weights go to --out/basalt_walk.pt for the BOT session's Luanti comparison (with vs without this pre-training).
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
EVERY, AHEAD = (
    2,
    10,
)  # one picture every 2 ticks (10 a second); the turn of the next 10 ticks (half a second)


def ticks(f: Path) -> list:
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                out.append(None)
    return out


def one(video: Path, acts: list, every: int = EVERY) -> list:
    """(picture, at, W, jump, turn in mouse counts) for the usable ticks."""
    dx = np.array(
        [((a or {}).get("mouse") or {}).get("dx", 0.0) or 0.0 for a in acts], float
    )
    v = cv2.VideoCapture(str(video))
    keep, i = [], 0
    while True:
        ok = v.grab()
        if not ok or i >= len(acts):
            break
        a = acts[i]
        if i % every == 0 and a and not a.get("isGuiOpen") and i + AHEAD < len(acts):
            ok, im = v.retrieve()
            if ok:
                keys = set((a.get("keyboard") or {}).get("keys") or [])
                pic = cv2.resize(
                    cv2.cvtColor(im, cv2.COLOR_BGR2RGB),
                    (160, 90),
                    interpolation=cv2.INTER_AREA,
                )
                keep.append((pic, i // 2, "key.keyboard.w" in keys, "key.keyboard.space" in keys, float(dx[i + 1 : i + 1 + AHEAD].sum())))  # fmt: skip
        i += 1
    v.release()
    return keep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument(
        "--every",
        type=int,
        default=EVERY,
        help="one picture every so many ticks (2 = 10 a second, 4 = 5 a second)",
    )
    a = ap.parse_args(argv)
    import gentle
    import picture_lesson as le

    gentle.begin("pre-training the walking network on BASALT FindCave")
    pieces = a.out / "pieces"
    pieces.mkdir(parents=True, exist_ok=True)
    found = []
    for mp4 in sorted(a.data.glob("*.mp4")):
        js = mp4.with_suffix(".jsonl")
        if js.exists():
            keep = one(mp4, ticks(js), a.every)
            if len(keep) >= 50:
                found.append((mp4.stem, keep))
                print(
                    json.dumps({"recording": mp4.stem[:30], "pictures": len(keep)}),
                    flush=True,
                )
    learned = [abs(x[4]) for n, (_, k) in enumerate(found) if n % 5 != 4 for x in k]
    scale = float(max(np.percentile(learned, 99), 1.0)) if learned else 1.0
    files, still, w_share = [], [], []
    for n, (name, keep) in enumerate(found):
        keep = [
            (p, t, w, j, float(np.clip(d / scale, -1, 1))) for p, t, w, j, d in keep
        ]
        f = pieces / f"rec{n:03}.npz"
        le.save_run(f, keep)
        files.append(f)
        w_share += [x[2] for x in keep]
        if n % 5 == 4:
            still += [abs(x[4]) for x in keep]
    res = le.train(files, a.out / "basalt_walk.pt", a.epochs)
    report = {"recordings": len(files), "pictures": res["pictures"], "turn_scale_mouse": round(scale, 1), "w_held_share": round(float(np.mean(w_share)), 3),
              "turn_error_never_turning": round(float(np.mean(still)), 3), **res["last"],
              "better_than_never_turning": res["last"]["turn_error"] < float(np.mean(still))}  # fmt: skip
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
