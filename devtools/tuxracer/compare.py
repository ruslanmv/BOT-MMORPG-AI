"""Straight, hand-written and learned on the same practice or choosing courses.

python devtools/tuxracer/compare.py --numbers .dev-data/tuxracer/p2/state.json --out rows.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn  # noqa: E402
import play  # noqa: E402

CHOOSE = ("secret_valleys", "frozen_lakes", "wild_mountains")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--numbers", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--courses", default=",".join(learn.PRACTICE))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--limit", type=float, default=300)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--display", type=int, default=90)
    a = ap.parse_args()
    courses = a.courses.split(",")
    if set(courses) & play.FINAL:
        raise SystemExit("the final courses stay closed")
    learned = json.loads(Path(a.numbers).read_text())["mean"]
    make = {"straight": play.Straight, "hand": play.Hand, "learned": lambda: play.Hand(learned)}  # fmt: skip
    jobs = [(c, p, k) for k in range(a.runs) for c in courses for p in make]

    def slot(s):
        for c, p, k in jobs[s :: a.procs]:
            try:
                r = {"player": p, "run": k, **play.run(c, make[p](), f":{a.display + s}", a.limit)}  # fmt: skip
            except Exception as e:  # noqa: BLE001
                r = {"player": p, "run": k, "course": c, "error": repr(e)}
            with open(a.out, "a") as f:
                f.write(json.dumps(r) + "\n")

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(slot, range(a.procs)))


if __name__ == "__main__":
    main()
