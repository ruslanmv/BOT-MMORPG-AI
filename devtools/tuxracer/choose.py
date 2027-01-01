"""Choose between two versions on the three choosing courses (docs/tux-racer-task.md).

python devtools/tuxracer/choose.py --out choose.jsonl after4=a.json after10=b.json
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare  # noqa: E402
import play  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("versions", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", type=int, default=90)
    a = ap.parse_args()
    numbers = {n: json.loads(Path(f).read_text()) for n, f in (v.split("=") for v in a.versions)}
    jobs = [(c, n, k) for k in range(2) for c in compare.CHOOSE for n in numbers]
    rows = []

    def slot(s):
        for c, n, k in jobs[s::3]:
            for _ in range(3):
                try:
                    r = {"version": n, "run": k, **play.run(c, play.Hand(numbers[n]), f":{a.display + s}", 300)}  # fmt: skip
                    break
                except Exception as e:  # noqa: BLE001
                    r = {"version": n, "run": k, "course": c, "error": repr(e)}
            rows.append(r)
            with open(a.out, "a") as f:
                f.write(json.dumps(r) + "\n")

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(slot, range(3)))
    for n in numbers:
        mine = [r for r in rows if r["version"] == n and "error" not in r]
        print(n, "finishes", sum(r["finished"] for r in mine), "of", len(mine), "fish", sum(r["fish"] for r in mine))


if __name__ == "__main__":
    main()
