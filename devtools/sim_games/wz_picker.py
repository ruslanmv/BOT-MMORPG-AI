"""Warzone 2100 strategy picker (docs/wz2100-strategy-picker.md), development only.

python3 devtools/sim_games/wz_picker.py play --maps Sk-Rush,Sk-Rush2 --out runs/wz-train.jsonl
python3 devtools/sim_games/wz_picker.py judge --train runs/wz-train.jsonl --test runs/wz-test.jsonl
"""

from __future__ import annotations

import argparse
import itertools
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wz_match

STYLES = sorted(wz_match.AIS)


def pairs():
    return [(a, b) for a, b in itertools.permutations(STYLES, 2)]


def wins_table(rows):
    """{(style, opponent): [wins, games]} from match rows (both sides counted)."""
    t = defaultdict(lambda: [0, 0])
    for r in rows:
        if r.get("winner") is None:
            continue
        a, b = r["p0"], r["p1"]
        t[(a, b)][1] += 1
        t[(b, a)][1] += 1
        t[(a, b) if r["winner"] == 0 else (b, a)][0] += 1
    return t


def rate(t, a, b):
    w, n = t.get((a, b), [0, 0])
    return w / n if n else 0.5


def train_picker(rows):
    t = wins_table(rows)
    pick = {
        o: max((s for s in STYLES if s != o), key=lambda s: (rate(t, s, o), s))
        for o in STYLES
    }
    overall = {
        s: sum(rate(t, s, o) for o in STYLES if o != s) / (len(STYLES) - 1)
        for s in STYLES
    }
    fixed = max(STYLES, key=lambda s: (overall[s], s))
    return {"pick": pick, "fixed": fixed, "overall": overall}


def judge(train_rows, test_rows):
    m = train_picker(train_rows)
    t = wins_table(test_rows)
    opps = STYLES
    picker = sum(rate(t, m["pick"][o], o) for o in opps) / len(opps)
    fixed = sum(rate(t, m["fixed"], o) for o in opps if o != m["fixed"]) / (
        len(opps) - 1
    )
    rnd = sum(rate(t, s, o) for o in opps for s in STYLES if s != o) / (
        len(opps) * (len(STYLES) - 1)
    )
    passed = picker >= rnd + 0.10 and picker >= fixed
    return {
        "model": m,
        "test": {
            "picker": round(picker, 3),
            "fixed": round(fixed, 3),
            "random": round(rnd, 3),
        },
        "pass": passed,
        "gain_over_fixed": picker > fixed,
        "undecided_test_games": sum(1 for r in test_rows if r.get("winner") is None),
    }


def play(maps, out, workers=3):
    jobs = [(m, a, b) for m in maps for a, b in pairs()]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a") as f, ThreadPoolExecutor(workers) as ex:
        for r in ex.map(lambda j: wz_match.run_match(*j), jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()
            print(
                r["map"],
                r["p0"],
                r["p1"],
                r["winner"],
                r["game_time_s"],
                r["wall_s"],
                flush=True,
            )


def load(path):
    return [json.loads(line) for line in open(path) if line.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("play")
    a.add_argument("--maps", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--workers", type=int, default=3)
    j = sub.add_parser("judge")
    j.add_argument("--train", required=True)
    j.add_argument("--test", required=True)
    args = p.parse_args()
    if args.cmd == "play":
        play(args.maps.split(","), args.out, args.workers)
    else:
        print(json.dumps(judge(load(args.train), load(args.test)), indent=1))


if __name__ == "__main__":
    main()
