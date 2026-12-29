"""Why did she end up on a rock? Every recovery of finished runs, sorted by cause. Reads notes and recordings on the PC, prints counts only: no picture, no place, no name. Sends nothing to the game.

    python devtools/wall_incidents/incidents.py RUN_FOLDER [RUN_FOLDER ...] --videos FOLDER_WITH_RECORDINGS --calibration calibration.json --weights way_eyes.pt [--chart causes.png]

An incident is a line of not_walking.jsonl: the walking picture was gone (climbing, swimming, a menu look the same) and she let go. It gets the FIRST cause that fits:
  no_evidence     no note within 3 s before it, or no recording that can be laid over the notes
  after_recovery  less than 8 s after she came off the last rock: the way off led into the next one
  known_place     within 10 map pixels of an earlier one of this run, the same way (50 degrees): she knew it and went again
  not_looking     she walked more than 68 degrees off the camera: no eyes could have seen it
  all_closed      in the last 3 s the eyes mostly called all three ways closed: no way out in the picture
  missed          the eyes never called that way closed in the last 6 s
  late            they did, for the first time less than 1.5 s before
  warned          they did in time, and she went on (the eyes only watch until they are approved, so that is no mistake of the steering yet)
Counted beside it, not a cause: "off_at_once", one try was enough. It holds the small ones and bushes that only looked like climbing; the notes cannot tell these apart."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "outdoor_obstacles"))
CAUSES = {
    "warned": "the eyes warned in time, nothing listened",
    "known_place": "a place she knew, again",
    "after_recovery": "the way off a rock led into the next",
    "missed": "the eyes saw nothing",
    "late": "the eyes warned too late",
    "all_closed": "all three ways called closed",
    "not_looking": "the camera looked elsewhere",
    "no_evidence": "too little written down",
}
AFTER_S, NEAR_PX, SAME_WAY, SIDE, BEFORE_S, LATE_S = 8.0, 10.0, 50, 68, 6.0, 1.5


def off(a, b) -> float:
    return abs((a - b + 180) % 360 - 180)


def lines(f: Path) -> list:
    out = []
    for x in (
        f.read_text(encoding="utf-8", errors="replace").splitlines()
        if f.exists()
        else ()
    ):
        try:
            out.append(json.loads(x))
        except ValueError:  # the last line may be half written
            continue
    return out


def causes(incidents, notes, looks) -> list:
    """One cause for each incident. ``notes``: rows of steps.jsonl; ``looks``: [(t, camera, {side: closed})] from the recording, or None when there is none."""
    notes = [
        r
        for r in notes
        if r.get("at") and r.get("way") is not None and r.get("camera") is not None
    ]
    out, earlier, last = [], [], None
    for e in incidents:
        t = e["t"]
        before = [r for r in notes if 0 <= t - r["t"] <= 3.0]
        r = before[-1] if before else None
        near = (
            any(
                np.hypot(*np.subtract(r["at"], q["at"])) <= NEAR_PX
                and off(r["way"], q["way"]) <= SAME_WAY
                for q in earlier
            )
            if r
            else False
        )
        cam = (r["camera"] + r.get("camera_fix", 0)) % 360 if r else 0
        if last is not None and t - last < AFTER_S:
            why = "after_recovery"
        elif r is None:
            why = "no_evidence"
        elif near:
            why = "known_place"
        elif off(r["way"], cam) > SIDE:
            why = "not_looking"
        else:
            seen = [
                (t - lt, lc, w) for lt, lc, w in looks or () if 0 <= t - lt <= BEFORE_S
            ]
            late3 = [w for d, _, w in seen if d <= 3.0]
            hits = [
                d
                for d, lc, w in seen
                if any(
                    shut and off(lc + side, r["way"]) <= 23 for side, shut in w.items()
                )
            ]
            if len(seen) < 4:
                why = "no_evidence"
            elif late3 and sum(all(w.values()) for w in late3) > len(late3) / 2:
                why = "all_closed"
            elif not hits:
                why = "missed"
            else:
                why = "late" if max(hits) < LATE_S else "warned"
        out.append(why)
        if r:
            earlier.append(r)
        last = t + 2.5 * max(
            1, len(e.get("scores", [])) - 1
        )  # every try takes about 2.5 s; the next one counts from her last step off
    return out


def watch(run: Path, video, read, eyes) -> tuple:
    """What the eyes say along a recording, in the run's own time: (looks, milliseconds, looks with all three closed). None when it fits nowhere."""
    import time

    import looked_at as la

    notes = [
        r
        for r in lines(run / "steps.jsonl")
        if r.get("camera") is not None and r.get("at")
    ]
    shots = list(la.film(video, read)) if notes else []
    late = (
        la.in_time(
            [(t, c) for t, _, c in shots],
            np.array([r["t"] for r in notes], float),
            np.array([r["camera"] for r in notes], float),
        )
        if shots
        else None
    )
    if late is None:
        return None, [], 0
    out, ms, shut = [], [], 0
    ts, fix = (
        np.array([r["t"] for r in notes], float),
        [r.get("camera_fix", 0) for r in notes],
    )
    for t, jpg, c in shots:
        im = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
        a = time.perf_counter()
        said = eyes.advice(im)
        ms.append((time.perf_counter() - a) * 1000)
        if said:
            ways = {side: bool(v["says_closed"]) for side, v in said["ways"].items()}
            shut += all(ways.values())
            out.append(
                (t - late, (c + fix[int(np.abs(ts - (t - late)).argmin())]) % 360, ways)
            )
    return out, ms, shut


def chart(n: Counter, path) -> None:
    """The Pareto chart: the most frequent cause first, and the share they make together."""
    rows, total, w, high = n.most_common(), sum(n.values()), 1100, 54
    im = np.full((90 + high * len(rows), w, 3), 255, np.uint8)
    cv2.putText(
        im,
        f"Why she ended up on a rock: {total} incidents",
        (20, 40),
        0,
        0.9,
        (30, 30, 30),
        2,
        cv2.LINE_AA,
    )
    run = 0
    for i, (k, v) in enumerate(rows):
        y, run = 75 + i * high, run + v
        cv2.putText(im, CAUSES[k], (20, y + 22), 0, 0.6, (30, 30, 30), 1, cv2.LINE_AA)
        long = int(380 * v / rows[0][1])
        cv2.rectangle(im, (490, y), (490 + long, y + 32), (190, 120, 40), -1)
        cv2.putText(
            im,
            f"{v}   together {100 * run / total:.0f} %",
            (500 + long, y + 22),
            0,
            0.6,
            (30, 30, 30),
            1,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(path), im)


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--videos", type=Path)
    ap.add_argument("--calibration")
    ap.add_argument("--weights")
    ap.add_argument("--chart", type=Path)
    a = ap.parse_args(argv)
    eyes = read = None
    films = {}
    if a.videos and a.weights and a.calibration:
        import looked_at as la
        import torch
        from advice import Advice

        torch.set_num_threads(min(4, torch.get_num_threads()))
        eyes, read = Advice(a.weights), la.camera(a.calibration)
        films = {p.stem: p for p in a.videos.rglob("*") if p.suffix.lower() in la.VIDEO}
    n, first, laid, ms, looked, shut, ahead = Counter(), 0, 0, [], 0, 0, 0
    for run in a.runs:
        found = lines(run / "not_walking.jsonl")
        looks = None
        if run.name in films:
            looks, m, s = watch(run, films[run.name], read, eyes)
            laid, ms, looked, shut = (
                laid + (looks is not None),
                ms + m,
                looked + len(looks or ()),
                shut + s,
            )
        ahead += sum(bool(w.get(0)) for _, _, w in looks or ())
        n.update(causes(found, lines(run / "steps.jsonl"), looks))
        first += sum(
            bool(e.get("left")) and len(e.get("scores", [])) == 2 for e in found
        )
    total = sum(n.values())
    say = {"runs": len(a.runs), "with_recording": laid, "incidents": total, "causes": dict(n.most_common()), "off_at_once": first,
           "ms_a_look": round(float(np.median(ms)), 1) if ms else None, "all_three_closed_share": round(shut / looked, 3) if looked else None, "straight_ahead_closed_share": round(ahead / looked, 3) if looked else None}  # fmt: skip
    print(json.dumps(say))
    run_ = 0
    for k, v in n.most_common():
        run_ += v
        print(f"{v:4d}  {100 * run_ / total:3.0f} %  {CAUSES[k]}")
    if a.chart and total:
        chart(n, a.chart)
    return say


if __name__ == "__main__":
    main()
