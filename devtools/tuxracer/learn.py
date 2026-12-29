"""Practice: change the player's numbers a little, race, keep what works (cross-entropy method, practice courses only).

python devtools/tuxracer/learn.py --out .dev-data/tuxracer/p1
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game  # noqa: E402
import play  # noqa: E402

PRACTICE = ("bunny_hill", "twisty_slope", "bumpy_ride", "this_means_something", "holygrail", "chinese_wall", "downhill_fear", "explore_mountains", "hippo_run")  # fmt: skip
WIDE = {"gain": 0.5, "lead": 0.3, "dead": 0.05, "near": 0.4, "tree": 0.8, "careful": 0.15, "home": 0.5}  # fmt: skip
BOUND = {"gain": (0.1, 4), "lead": (0, 2), "dead": (0.01, 0.4), "near": (0, 3), "tree": (0, 5), "careful": (0.05, 1), "home": (-2, 2)}  # fmt: skip


def total(course: str) -> int:
    """All fish on a course (for the practice score; the player never sees this)."""
    return len(re.findall(r"\[name\]\s*herring", (game.COURSES / course / "items.lst").read_text(errors="replace")))  # fmt: skip


def score(r: dict, limit: float) -> float:
    """Share of the fish, a little for the finish and for speed."""
    return r["fish"] / max(1, total(r["course"])) + (0.2 + 0.2 * (1 - r["seconds"] / limit) if r["finished"] else 0)  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--players", type=int, default=12)
    ap.add_argument("--courses", type=int, default=3)
    ap.add_argument("--best", type=int, default=4)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--limit", type=float, default=60)
    ap.add_argument("--display", type=int, default=90)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / "state.json"
    st = json.loads(f.read_text()) if f.exists() else {"round": 0, "mean": dict(play.HAND), "wide": dict(WIDE)}  # fmt: skip
    for k in range(st["round"] + 1, a.rounds + 1):
        t0, rnd = time.time(), random.Random(k)
        tries = [dict(st["mean"])]  # the best guess so far always races too
        while len(tries) < a.players:
            tries.append({n: round(min(BOUND[n][1], max(BOUND[n][0], rnd.gauss(m, st["wide"][n]))), 4) for n, m in st["mean"].items()})  # fmt: skip
        courses = rnd.sample(PRACTICE, a.courses)
        jobs = [(i, c) for c in courses for i in range(len(tries))]

        def race(job, slot):
            for _ in range(2):  # a game that does not start is started again
                try:
                    return {"try": job[0], **play.run(job[1], play.Hand(tries[job[0]]), f":{a.display + slot}", a.limit)}  # fmt: skip
                except Exception as e:  # noqa: BLE001
                    last = repr(e)
            return {"try": job[0], "course": job[1], "error": last}

        with ThreadPoolExecutor(a.procs) as ex:
            rows = [r for part in ex.map(lambda s: [race(j, s) for j in jobs[s :: a.procs]], range(a.procs)) for r in part]  # fmt: skip
        ok = [r for r in rows if "error" not in r]
        usual = {c: sum(v) / len(v) for c in courses if (v := [score(r, a.limit) for r in ok if r["course"] == c])}  # fmt: skip
        # every course counts the same: 1.0 is what this round's players usually reach there
        got = {i: [score(r, a.limit) / max(0.01, usual[r["course"]]) for r in ok if r["try"] == i] for i in range(len(tries))}  # fmt: skip
        fit = {i: sum(v) / len(v) for i, v in got.items() if len(v) == len(courses)}
        if len(fit) < a.best + 2:
            print(json.dumps({"round": k, "error": "too few races ended"}), flush=True)
            continue
        top = sorted(fit, key=lambda i: -fit[i])[: a.best]
        for n in st["mean"]:
            v = [tries[i][n] for i in top]
            m = sum(v) / len(v)
            sd = (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5
            st["mean"][n] = round(0.3 * st["mean"][n] + 0.7 * m, 4)
            st["wide"][n] = round(
                max(0.12 * WIDE[n], 0.4 * st["wide"][n] + 0.6 * sd), 4
            )
        st["round"] = k
        f.with_suffix(".tmp").write_text(json.dumps(st))
        f.with_suffix(".tmp").replace(f)
        line = {"round": k, "courses": courses, "guess": round(fit.get(0, -1), 3), "usual": {c: round(v, 3) for c, v in usual.items()},
                "best": round(fit[top[0]], 3), "looks": min(r.get("looks_a_second", 0) for r in rows), "numbers": st["mean"], "s": round(time.time() - t0)}  # fmt: skip
        with (out / "log.jsonl").open("a") as h:
            h.write(json.dumps(line) + "\n")
        with (out / "races.jsonl").open("a") as h:
            h.write("".join(json.dumps({"round": k, **r}) + "\n" for r in rows))
        print(json.dumps(line), flush=True)


if __name__ == "__main__":
    main()
