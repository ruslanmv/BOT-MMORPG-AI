"""What do the runs that never arrive spend their time on? Counts the engine's reasons, and shows its last choices.

python devtools/explore/maze_why_late.py --seeds 31001-31100
"""

from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maze_memory  # noqa: E402
import maze_stress as stress  # noqa: E402

CASES = {
    "hard to see 10%": {"hard": 0.10, "walk_look": True},
    "everything a bit wrong": {
        "miss": 0.03,
        "hard": 0.05,
        "false": 0.05,
        "drift": 0.12,
        "walk_look": True,
    },
    "miss 5%, also just before walking": {"miss": 0.05, "walk_look": True},
    "drift three times as big": {"drift": 0.24},
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", default="31001-31100")
    lo, hi = map(int, ap.parse_args(argv).seeds.split("-"))
    made = []

    class Watched(maze_memory.Memory):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            made.append(self)

    stress.Memory = Watched
    for case, kw in CASES.items():
        why, places, last = collections.Counter(), [], []
        for seed in range(lo, hi + 1):
            made.clear()
            if stress.go(seed, **kw)["end"] == "arrived":
                continue
            log = made[0].log
            why.update(
                x["why"]
                for x in log
                if x["way"] is not None or x["why"] == "path blocked"
            )
            places.append(len(made[0].places))
            last.append(
                [(x["at"], x["way"], x["why"]) for x in log if x["way"] is not None][
                    -5:
                ]
            )
        print(
            f"{case}: {len(places)} did not arrive; places on their maps {sorted(places)}"
        )
        print("  ", why.most_common(8))
        for x in last[:2]:
            print("   last choices", x)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
