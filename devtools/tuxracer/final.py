"""The final test of docs/tux-racer-task.md: once, with frozen numbers.

python devtools/tuxracer/final.py --numbers frozen.json --sha <first 16 of its sha256, as written in the task page> --out final.jsonl
python devtools/tuxracer/final.py --verdict final.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import play  # noqa: E402

ORDER = ("straight", "hand", "learned")


def verdict(rows: list) -> dict:
    """The four points of the rule, nothing else."""
    at = {(r["course"], r["player"], r["run"]): r for r in rows}
    courses = sorted(play.FINAL)
    fish = {p: {c: sum(at[c, p, k]["fish"] for k in range(4)) for c in courses} for p in ORDER}
    ends = {p: sum(at[c, p, k]["finished"] for c in courses for k in range(4)) for p in ORDER}
    both = [(at[c, "learned", k]["seconds"], at[c, "straight", k]["seconds"]) for c in courses for k in range(4)
            if at[c, "learned", k]["finished"] and at[c, "straight", k]["finished"]]  # fmt: skip
    slower = sum(a for a, _ in both) / max(1, sum(b for _, b in both)) - 1 if both else None
    more = sum(fish["learned"][c] > fish["straight"][c] for c in courses)
    points = {
        "1 finishes at least 20 of 24": ends["learned"] >= 20,
        "2 more fish than straight on at least 5 of 6 courses": more >= 5,
        "3 more fish in total than hand-written": sum(fish["learned"].values()) > sum(fish["hand"].values()),
        "4 at most 25 % slower than straight": slower is not None and slower <= 0.25,
    }
    return {"PASS": all(points.values()), "points": points, "finishes": ends, "fish": fish, "courses_with_more_fish": more,
            "slower_than_straight": slower, "pairs_compared": len(both)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--numbers")
    ap.add_argument("--sha")
    ap.add_argument("--out")
    ap.add_argument("--verdict")
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--display", type=int, default=90)
    a = ap.parse_args()
    if a.verdict:
        rows = [json.loads(x) for x in Path(a.verdict).read_text().splitlines()]
        print(json.dumps(verdict([r for r in rows if "error" not in r]), indent=1))
        return
    raw = Path(a.numbers).read_bytes()
    if hashlib.sha256(raw).hexdigest()[:16] != a.sha:
        raise SystemExit("these are not the frozen numbers")
    out = Path(a.out)
    done = {(r["course"], r["player"], r["run"]) for r in map(json.loads, out.read_text().splitlines()) if "error" not in r} if out.exists() else set()  # fmt: skip
    learned = json.loads(raw)
    make = {"straight": play.Straight, "hand": play.Hand, "learned": lambda: play.Hand(learned)}  # fmt: skip
    jobs = [(c, p, k) for k in range(4) for c in sorted(play.FINAL) for p in ORDER if (c, p, k) not in done]  # fmt: skip

    def slot(s):
        for c, p, k in jobs[s :: a.procs]:
            r = {}
            for _ in range(3):  # only a game that does not start is started again; a race that was played always counts
                try:
                    r = {"player": p, "run": k, **play.run(c, make[p](), f":{a.display + s}", 300)}  # fmt: skip
                    break
                except Exception as e:  # noqa: BLE001
                    r = {"player": p, "run": k, "course": c, "error": repr(e)}
            with out.open("a") as f:
                f.write(json.dumps(r) + "\n")

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(slot, range(a.procs)))


if __name__ == "__main__":
    main()
