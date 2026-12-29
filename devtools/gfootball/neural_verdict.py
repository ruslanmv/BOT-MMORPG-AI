"""Verdict of docs/gfootball-neural-task.md from the saved final matches (whole numbers only).

python3 devtools/gfootball/neural_verdict.py network.jsonl v6.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

FINAL = list(range(7001, 7021))
LEVELS = ("easy", "medium", "hard")


def load(path: str) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def table(rows: list[dict]) -> dict | None:
    got: dict = {}
    for r in rows:
        k = (r["level"], r["seed"])
        got[k] = None if k in got or r.get("error") else (r["ours"], r["theirs"])
    if any(got.get((lv, s)) is None for lv in LEVELS for s in FINAL):
        return None
    return got


def verdict(net_rows: list[dict], v6_rows: list[dict], final=None) -> dict:
    global FINAL
    if final is not None:
        FINAL = final
    n, t = table(net_rows), table(v6_rows)
    if n is None or t is None:
        return {
            "verdict": "NO VERDICT",
            "why": "not every one of the 120 final matches ran once without an error",
        }

    def wins(tab, lv):
        return sum(tab[(lv, s)][0] > tab[(lv, s)][1] for s in FINAL)

    def gd(tab, lvs):
        return sum(tab[(lv, s)][0] - tab[(lv, s)][1] for lv in lvs for s in FINAL)

    out = {"net_easy_wins": wins(n, "easy"), "net_medium_gd": gd(n, ["medium"]), "net_hard_gd": gd(n, ["hard"]),
           "v6_easy_wins": wins(t, "easy"), "v6_medium_gd": gd(t, ["medium"]), "v6_hard_gd": gd(t, ["hard"])}  # fmt: skip
    out["verdict"] = (
        "PASS" if out["net_easy_wins"] >= 14 and out["net_medium_gd"] > 0 else "FAIL"
    )
    better = gd(n, ["medium", "hard"]) - gd(t, ["medium", "hard"]) >= 10
    out["beats_teacher"] = "yes" if better else "no"
    return out


if __name__ == "__main__":
    print(json.dumps(verdict(load(sys.argv[1]), load(sys.argv[2]))))
