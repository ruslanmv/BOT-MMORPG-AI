"""Drive the picture player in the lesson world (fast, same pictures as the real game) on practice and choosing courses. Not the test.

python trial.py net.pt [--courses secret_valleys frozen_lakes] [--procs 4]
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import lessons
import numpy as np
from courses import CHECK, PRACTICE


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("net")
    ap.add_argument("--courses", nargs="*")
    ap.add_argument("--limit", type=float, default=300)
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    jobs = [c for c in CHECK + PRACTICE if not a.courses or c[1] in a.courses]
    rows = []

    def work(s):
        w = lessons.World("plan", quiet=True)
        for course in jobs[s :: a.procs]:
            player = lessons.Student(a.net, np.random.default_rng(0), 1.1)
            _, _, end = w.drive(course, 0, 0.0, player, a.limit, patience=a.limit)
            rows.append(end)
            print(json.dumps({"course": course[1], **end}), flush=True)
        w.say("quit")

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(work, range(a.procs)))
    print(f"finished {sum(r['finished'] for r in rows)} of {len(rows)}, {sum(r['fish'] for r in rows)} fish, put back {sum(r['back'] for r in rows)} times")


if __name__ == "__main__":
    main()
