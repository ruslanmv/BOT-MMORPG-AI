"""Offline checks for Test 01 using the owner's local files. Never sends input."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2

import check_camera
import road_trial as trial
from temple_route import TempleMap


def inspect_walk(folder, route):
    rows = [
        json.loads(s)
        for s in (folder / "walk.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    first = rows[0]
    if (
        first.get("stage")
        or first.get("route") != "Test 01"
        or not all(first.get(k) for k in ("combat", "enemy_detection", "follow_camera"))
    ):
        raise ValueError(
            "expected a scored Test 01 run with combat, detection and forward camera"
        )
    score = check_camera.summary(rows)
    fixes = [r for r in rows if r.get("event") in ("walk", "pan", "arrived")]
    distances = [min(math.dist(p, r["pos"]) for p in route.path) for r in fixes]
    # Rebuild the passage from actual coordinates, never from 'arrived' alone.
    reached = []
    for row in fixes:
        if len(reached) == len(route.stops):
            break
        if math.dist(row["pos"], route.path[route.stops[len(reached)]]) <= 4:
            reached.append(chr(65 + len(reached)))
    verified = (
        score == result["camera"]
        and len(reached) == len(route.stops)
        and len(distances) > 0
        and sum(d <= 5 for d in distances) >= 0.9 * len(distances)
        and math.dist(rows[-1]["pos"], route.path[-1]) <= 4
        and trial.temple_passed(result, len(route.stops))
    )
    return dict(
        camera=score,
        reached=reached,
        fixes=len(fixes),
        maximum=round(max(distances, default=0), 2),
        verified=verified,
    )


def encounter_signals(folder):
    """Count detector activations in stored encounters. These are not truth labels."""
    detector = trial.drive.survival_engine
    total = bars = arrows = both = meetings = seen = 0
    for meta in sorted(folder.glob("*/meeting.json")):
        meetings += 1
        found = False
        for path in sorted(meta.parent.glob("*.jpg")):
            frame = cv2.imread(str(path))
            if frame is None:
                raise ValueError("unreadable encounter picture")
            b = bool(detector.healthbar.find(frame, detector.BAR))
            a = bool(detector.red_arrows.arrows(frame))
            total += 1
            bars += b
            arrows += a
            both += int(b and a)
            found |= a or b
        seen += found
    if not total:
        raise ValueError("no encounter pictures")
    return dict(
        meetings=meetings,
        with_signal=seen,
        frames=total,
        bars=bars,
        arrows=arrows,
        both=both,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=trial.DATA / "trail-navigator")
    parser.add_argument(
        "--trial", type=Path, help="Directory containing walk.jsonl and result.json"
    )
    parser.add_argument(
        "--meetings", type=Path, help="Optional local encounter collection"
    )
    args = parser.parse_args()
    maps = [
        cv2.imread(str(args.data / f"temple-{name}.png"))
        for name in ("map", "mini", "drawing")
    ]
    route = TempleMap(*maps, trial.AREA)
    print(
        "Calibration",
        route.inliers,
        "scale",
        round(route.scale, 5),
        "max disagreement",
        round(route.error, 2),
    )
    if args.meetings:
        print("Encounter signals", json.dumps(encounter_signals(args.meetings)))
    if args.trial:
        result = inspect_walk(args.trial, route)
        print("Replay", json.dumps(result))
        if not result["verified"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
