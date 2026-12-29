"""Read one game step by step: what the AI did, and where the soldiers really were (dev only).

    python devtools/luanti_shooter/trace.py RUN/ai-town-345 EVERY FROM TO     (every how many looks, seconds)

E and F: the two closest enemies and friends as (blocks away, degrees from the middle of the view), from the game's own log.
"""

from __future__ import annotations

import bisect
import json
import math
import sys


def main() -> int:
    name, every, lo, hi = (
        sys.argv[1],
        int(sys.argv[2]),
        float(sys.argv[3]),
        float(sys.argv[4]),
    )
    log = [json.loads(x) for x in open(name + ".truth.jsonl")]
    states = [e for e in log if "yaw" in e]
    rows = [json.loads(x) for x in open(name + ".decisions.jsonl")]
    times = [s["t"] for s in states]
    for e in log:
        if (
            "event" in e
            and lo <= e["t"] <= hi
            and (e["event"] != "hit" or e.get("down") or "player" in (e["by"], e["on"]))
        ):
            print(
                e["t"],
                e["event"],
                e.get("by"),
                "->",
                e.get("on"),
                "down" if e.get("down") else "",
            )
    for i, r in enumerate(rows):
        if i % every or not lo <= r["t"] <= hi:
            continue
        s = states[min(len(states) - 1, bisect.bisect(times, r["t"] - 0.03))]
        yaw, near = -math.degrees(s["yaw"]), {1: [], 2: []}
        for _, team, x, _, z in s.get("people") or []:
            dx, dz = x - s["x"], z - s["z"]
            near[team].append(
                (
                    round(math.hypot(dx, dz)),
                    round((-math.degrees(math.atan2(-dx, dz)) - yaw + 180) % 360 - 180),
                )
            )
        place = (round(s["x"]), round(s["y"]), round(s["z"]))
        print(
            r["t"],
            r["mode"],
            "".join(r["keys"]),
            place,
            "hp",
            s["hp"],
            "E",
            sorted(near[2])[:2],
            "F",
            sorted(near[1])[:2],
            "T",
            r.get("target"),
            "clip",
            r.get("clip"),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
