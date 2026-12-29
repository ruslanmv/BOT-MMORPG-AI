"""Practice only: what the shooter believed next to where the soldiers really were. python compare.py RUN-NAME (without .decisions.jsonl)"""

import bisect
import collections
import json
import math
import sys


def turn(a):
    return (a + 180) % 360 - 180


def main(name):
    truth = [json.loads(x) for x in open(name + ".truth.jsonl")]
    steps = [e for e in truth if "yaw" in e]
    rows = [json.loads(x) for x in open(name + ".decisions.jsonl")]
    ts = [s["t"] for s in steps]
    n = collections.Counter()
    for r in rows:
        s = steps[min(len(steps) - 1, bisect.bisect(ts, r["t"]))]
        yaw = -math.degrees(s["yaw"])
        real = []
        for who, team, x, y, z in s.get("people") or []:
            dx, dz = x - s["x"], z - s["z"]
            real.append(
                (
                    round(turn(-math.degrees(math.atan2(-dx, dz)) - yaw), 1),
                    round(math.hypot(dx, dz), 1),
                    team,
                    who,
                )
            )
        if r.get("target"):
            a, d, _ = r["target"]
            best = min(
                real,
                key=lambda q: abs(turn(q[0] - a)) + 0.3 * abs(q[1] - d),
                default=None,
            )
            ok = (
                best
                and abs(turn(best[0] - a)) < 6
                and abs(best[1] - d) < 0.4 * best[1] + 2
            )
            what = "enemy" if ok and best[2] == 2 else "friend" if ok else "nobody"
            n[f"target is {what}"] += 1
            if r["mode"] == "shoot":
                n[f"shot at {what}"] += 1
                print(
                    r["t"],
                    "target",
                    r["target"],
                    "nearest real",
                    best,
                    "pitch",
                    r["pitch"],
                    round(math.degrees(s["pitch"]), 1),
                )
    print(dict(n), "modes", dict(collections.Counter(r["mode"] for r in rows)))


if __name__ == "__main__":
    main(sys.argv[1])
