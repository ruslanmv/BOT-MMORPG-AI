"""Turn run videos into a training dataset (the owner, 2026-12-28: "a dataset is the features extracted from the videos, ready for
training", not whole videos). Offline; reads recordings and run notes, writes one folder per run, deletes nothing.

    python devtools/learning_lab/video_features.py --videos F:/botmmo-recordings/genshin-videos --runs .dev-data/game_sessions \\
        --calibration .dev-data/game_sessions/calibration.json --out .dev-data/datasets/genshin-walk [--every 0.5] [--width 448]

Per run: frames/<seconds>.jpg (2 a second, 448 px wide) and labels.jsonl, one line per picture, in the run's own clock (the video is
laid over the notes by the camera seen on the small map, outdoor_obstacles/looked_at.in_time):
  t, keys, way, camera, at, health, walking_hud, road         the note nearest in time (within 1 s)
  moved_2s        how far she got on the small map in the next 2 seconds
  stuck_2s        a wall/climb incident (not_walking.jsonl) within the next 2.5 s: the way ahead was closed
  new_square_5s   a new square within the next 5 seconds: exploring worked
Runs whose video does not fit its notes are left out and named in summary.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_obstacles"))
import looked_at as la  # noqa: E402


def lines(f: Path) -> list:
    return (
        [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if f.exists()
        else []
    )


def between(notes: list, t: float):
    """Camera (unwrapped) and place interpolated between the two notes around ``t``. The notes come about once a second and the
    pictures twice: taking the nearest note turned a smooth 10 degree-per-half-second turn into 0, 20, 0, 20 (ChatGPT's review,
    2026-12-29). None outside the notes."""
    ts = np.array([r["t"] for r in notes], float)
    if t < ts[0] or t > ts[-1]:
        return None
    j = int(np.searchsorted(ts, t))
    i = max(0, j - 1)
    j = min(j, len(ts) - 1)
    w = 0.0 if ts[j] == ts[i] else (t - ts[i]) / (ts[j] - ts[i])
    ci, cj = notes[i]["camera"], notes[j]["camera"]
    d = (cj - ci + 180) % 360 - 180
    cam = (ci + w * d) % 360
    ai, aj = np.array(notes[i]["at"], float), np.array(notes[j]["at"], float)
    return round(float(cam), 1), [round(float(v), 2) for v in ai + w * (aj - ai)]


def labels(notes: list, incidents: list, t: float) -> dict | None:
    ts = np.array([r["t"] for r in notes], float)
    k = int(np.abs(ts - t).argmin())
    if abs(ts[k] - t) > 1.0:
        return None
    r = notes[k]
    out = {
        "t": round(t, 2),
        **{
            x: r.get(x)
            for x in ("keys", "way", "camera", "at", "health", "walking_hud", "road")
        },
    }
    b = between(notes, t)
    if (
        b is not None
    ):  # keys and health stay the nearest note's; camera and place move smoothly
        out["camera"], out["at"] = b
    later = [n for n in notes if t < n["t"] <= t + 2.0 and n.get("at") and r.get("at")]
    out["moved_2s"] = (
        round(float(np.hypot(*(np.array(later[-1]["at"]) - np.array(r["at"])))), 2)
        if later
        else None
    )
    out["stuck_2s"] = any(t < e["t"] <= t + 2.5 for e in incidents)
    sq = r.get("squares")
    out["new_square_5s"] = (
        any((n.get("squares") or 0) > (sq or 0) for n in notes if t < n["t"] <= t + 5.0)
        if sq is not None
        else None
    )
    return out


def relabel(run: Path, dest: Path) -> dict:
    """New labels.jsonl for pictures already extracted (their names are the run's seconds): no video is read again."""
    notes = [
        r
        for r in lines(run / "steps.jsonl")
        if r.get("camera") is not None and r.get("at")
    ]
    incidents = lines(run / "not_walking.jsonl")
    rows = []
    for f in sorted((dest / "frames").glob("*.jpg")):
        lab = labels(notes, incidents, float(f.stem))
        if lab is not None:
            rows.append({"frame": f"frames/{f.name}", **lab})
    (dest / "labels.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    return {"run": run.name, "frames": len(rows)}


def one(run: Path, video: Path, read, out: Path, every: float, width: int) -> dict:
    notes = [
        r
        for r in lines(run / "steps.jsonl")
        if r.get("camera") is not None and r.get("at")
    ]
    if len(notes) < 5:
        return {"run": run.name, "left_out": "too few notes"}
    shots = list(la.film(video, read, every))
    late = la.in_time([(t, c) for t, _, c in shots], np.array([r["t"] for r in notes], float), np.array([r["camera"] for r in notes], float)) if shots else None  # fmt: skip
    if late is None:
        return {"run": run.name, "left_out": "the video does not fit its notes"}
    incidents = lines(run / "not_walking.jsonl")
    dest = out / run.name
    (dest / "frames").mkdir(parents=True, exist_ok=True)
    rows = []
    for tv, jpg, _ in shots:
        lab = labels(notes, incidents, tv - late)
        if lab is None:
            continue
        im = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
        im = cv2.resize(
            im,
            (width, round(width * im.shape[0] / im.shape[1])),
            interpolation=cv2.INTER_AREA,
        )
        name = f"{lab['t']:08.2f}.jpg"
        cv2.imwrite(str(dest / "frames" / name), im, [cv2.IMWRITE_JPEG_QUALITY, 88])
        rows.append({"frame": f"frames/{name}", **lab})
    (dest / "labels.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    return {
        "run": run.name,
        "frames": len(rows),
        "stuck": sum(r["stuck_2s"] for r in rows),
        "offset_s": round(float(late), 2),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--every", type=float, default=0.5)
    ap.add_argument("--width", type=int, default=448)
    ap.add_argument("--most", type=int, default=0)
    ap.add_argument(
        "--relabel",
        action="store_true",
        help="only new labels for pictures already extracted (no video)",
    )
    a = ap.parse_args(argv)
    if a.relabel:
        for d in sorted(x for x in a.out.iterdir() if (x / "frames").exists()):
            print(json.dumps(relabel(a.runs / d.name, d)), flush=True)
        return 0
    read = la.camera(a.calibration)
    films = sorted(p for p in a.videos.rglob("*") if p.suffix.lower() in la.VIDEO)
    a.out.mkdir(parents=True, exist_ok=True)
    done = {d.name for d in a.out.iterdir() if (d / "labels.jsonl").exists()}
    results = []
    for v in films[: a.most or None]:
        run = a.runs / v.stem
        if v.stem in done or not run.exists():
            continue
        try:
            r = one(run, v, read, a.out, a.every, a.width)
        except (
            Exception
        ) as e:  # a broken recording (moov atom missing) must not stop the night
            r = {"run": v.stem, "left_out": f"{type(e).__name__}: {e}"[:120]}
        results.append(r)
        print(json.dumps(r), flush=True)
    s = {"runs_done": sum("frames" in r for r in results), "frames": sum(r.get("frames", 0) for r in results), "left_out": [r for r in results if "left_out" in r]}  # fmt: skip
    (a.out / "summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps({k: (len(v) if k == "left_out" else v) for k, v in s.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
