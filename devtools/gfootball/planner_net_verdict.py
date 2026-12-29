"""Verdict of docs/gfootball-planner-net-task.md (whole numbers; no verdict without all 180 final matches).

python3 devtools/gfootball/planner_net_verdict.py network2.jsonl network1.jsonl v6.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import neural_verdict as nv  # noqa: E402

FINAL = list(range(8001, 8021))


def verdict(net2: list[dict], net1: list[dict], v6: list[dict]) -> dict:
    nv.FINAL = FINAL
    a, b, c = nv.table(net2), nv.table(net1), nv.table(v6)
    if a is None or b is None or c is None:
        return {
            "verdict": "NO VERDICT",
            "why": "not every one of the 180 final matches ran once without an error",
        }

    def gd(t, lvs):
        return sum(t[(lv, s)][0] - t[(lv, s)][1] for lv in lvs for s in FINAL)

    easy = sum(a[("easy", s)][0] > a[("easy", s)][1] for s in FINAL)
    mh = ("medium", "hard")
    out = {"net2_easy_wins": easy, "net2_medium_gd": gd(a, ["medium"]), "net2_hard_gd": gd(a, ["hard"]),
           "net1_medium_hard_gd": gd(b, mh), "v6_medium_hard_gd": gd(c, mh), "net2_medium_hard_gd": gd(a, mh)}  # fmt: skip
    out["verdict"] = "PASS" if easy >= 14 and out["net2_medium_gd"] > 0 else "FAIL"
    out["beats_v6"] = "yes" if gd(a, mh) - gd(c, mh) >= 10 else "no"
    out["beats_version1"] = "yes" if gd(a, mh) - gd(b, mh) >= 10 else "no"
    return out


if __name__ == "__main__":
    load = nv.load
    print(json.dumps(verdict(load(sys.argv[1]), load(sys.argv[2]), load(sys.argv[3]))))
