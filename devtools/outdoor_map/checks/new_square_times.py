"""When was new ground found? Numbers only, from the logs of finished runs: no picture, no place, no name.

python devtools/outdoor_map/checks/new_square_times.py FOLDER_WITH_RUNS --since 1227232200 --out times.jsonl

One line per run: its number, how long it was, the squares known at its start (0 or few = a fresh area; as many as at the end of
the run before = the same area), the seconds at which squares were added, climbs, and the seconds of teleport tries.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def times(folder: Path) -> dict | None:
    rows = []
    for line in (folder / "steps.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:  # a line cut short by a crash
            continue
    walk = [r for r in rows if "squares" in r and "t" in r]
    if not walk:
        return None
    news = [[round(b["t"]), b["squares"] - a["squares"]] for a, b in zip(walk, walk[1:]) if b["squares"] > a["squares"]]  # fmt: skip
    return {
        "run": folder.name.split("-")[-1],
        "seconds": round(walk[-1]["t"]),
        "squares_at_start": walk[0]["squares"],
        "squares_at_end": walk[-1]["squares"],
        "new": news,
        "climbs": sorted(
            int(p.stem.split("_")[-1]) for p in folder.glob("not_walking_*.jpg")
        ),
        "teleports": [
            [round(r["t"]), bool(r["teleport"].get("ok"))]
            for r in rows
            if isinstance(r.get("teleport"), dict)
        ],  # fmt: skip
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument(
        "--since",
        default="",
        help="only runs whose number is not smaller, like 1227232200",
    )
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    runs = [p.parent for p in sorted(a.folder.glob("*/steps.jsonl")) if p.parent.name.split("-")[-1] >= a.since]  # fmt: skip
    got = [t for t in map(times, runs) if t]
    a.out.write_text("".join(json.dumps(t) + "\n" for t in got), encoding="utf-8")
    print(
        f"{len(got)} runs, {sum(len(t['new']) for t in got)} moments with new ground -> {a.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
