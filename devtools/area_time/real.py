"""The runs of a night on the PC (new_square_times.py, numbers only) as logs for rules.py: runs that begin with the squares the one before ended with are one area.

python devtools/area_time/real.py times.jsonl OUT.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def areas(runs) -> list:
    out, last = [], None
    for r in runs:
        if not str(r["run"]).isdigit():
            continue
        same = last is not None and r["squares_at_start"] > 3 and 0 <= r["squares_at_start"] - last <= 3  # fmt: skip
        if not same:
            out.append({"area": r["run"], "known": r["squares_at_start"], "seconds": 0, "found": [], "climbs": 0, "runs": 0})  # fmt: skip
        a = out[-1]
        for t, n in r["new"]:
            a["found"] += [a["seconds"] + t] * n
        a["seconds"] += r["seconds"]
        a["climbs"] += len(r["climbs"])
        a["runs"] += 1
        last = r["squares_at_end"]
    for a in out:
        a["minutes"], a["ended"] = round(a.pop("seconds") / 60, 2), ""
    return out


if __name__ == "__main__":
    rows = areas([json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()])
    Path(sys.argv[2]).write_text("".join(json.dumps(r) + "\n" for r in rows))
    for r in rows:
        by = [sum(60 * k <= t < 60 * (k + 1) for t in r["found"]) for k in range(int(r["minutes"]) + 1)]  # fmt: skip
        print(r["area"], "known", r["known"], "runs", r["runs"], "min", r["minutes"], "climbs", r["climbs"], "found", len(r["found"]), by)  # fmt: skip
