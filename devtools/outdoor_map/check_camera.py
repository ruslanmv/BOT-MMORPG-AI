"""Measure forward framing from local numeric walking logs. No game input."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median

from travel_camera import FollowCamera, signed


def travel(rows, i):
    """Direction from positions, independent of steering keys and the planned aim."""
    first = rows[i]
    if not first.get("key"):
        return None
    for j in range(i + 1, len(rows)):
        row = rows[j]
        if (
            not row.get("key")
            or row["forward"] != first["forward"]
            or row["t"] - rows[j - 1]["t"] > 1
        ):
            break
        if row["t"] - first["t"] >= 1.5:
            x, y = first["pos"]
            u, v = row["pos"]
            if math.hypot(u - x, v - y) >= 2:
                return math.degrees(math.atan2(u - x, y - v))
            break
    return None


def measure(rows, angles):
    errors = []
    for i, cam in angles.items():
        direction = travel(rows, i)
        if direction is not None:
            errors.append(abs(signed(direction - cam)))
    good = sum(e <= 30 for e in errors)
    return dict(
        samples=len(errors),
        within_30=good,
        percent=round(100 * good / len(errors), 1) if errors else None,
        median=round(median(errors), 1) if errors else None,
        meets_angles=bool(
            errors and good >= 0.8 * len(errors) and median(errors) <= 15
        ),
    )


def replay(rows, path, gain):
    camera = FollowCamera()
    angle = None
    samples = {}
    turns = 0
    for i, r in enumerate(rows):
        if not r.get("key"):
            continue
        if angle is None:
            angle = r["cam"]
        samples[i] = angle
        observed = (round(angle / 3) * 3 + (3 if len(samples) % 2 else -3)) % 360
        road = path if r["forward"] else path[::-1]
        step = camera.plan(
            road, r["index"], r["forward"], camera.stabilize(observed), observed, r["t"]
        )
        camera.sent(step, observed, r["t"])
        turns += int(step.stationary)
        angle = (angle + gain * step.yaw) % 360
    return dict(pans=turns, **measure(rows, samples))


def summary(rows):
    walks = {i: r["cam"] for i, r in enumerate(rows) if r.get("key")}
    return dict(
        walks=len(walks),
        backward=sum("s" in rows[i]["key"] for i in walks),
        pans=sum(r.get("event") == "pan" for r in rows),
        max_walking_yaw=max((abs(rows[i].get("yaw", 0)) for i in walks), default=0),
        **measure(rows, walks),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument(
        "--replay", type=Path, help="Local guidance.json for a simulated comparison"
    )
    args = parser.parse_args()
    rows = [json.loads(s) for s in args.log.read_text(encoding="utf-8").splitlines()]
    print("Recorded", summary(rows))
    if args.replay:
        path = json.loads(args.replay.read_text(encoding="utf-8"))["routes"][0][
            "points"
        ]
        for gain in (0.85, 1, 1.15):
            print("Simulated gain", gain, replay(rows, path, gain))


if __name__ == "__main__":
    main()
