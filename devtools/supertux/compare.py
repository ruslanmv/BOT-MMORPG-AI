"""The verdict of docs/supertux-play-task.md, counted from saved runs (whole numbers only).

    python3 devtools/supertux/compare.py ours.jsonl baseline.jsonl [--split final]
Refuses a verdict ("NO VERDICT") unless both players have one error-free run on every level of the split.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

NEED_FINISHED = 8  # of 15
NEED_MORE_THAN_BASELINE = 4


def runs(path: str) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def verdict(ours: list[dict], base: list[dict], levels: list[str]) -> dict:
    out = {"levels": len(levels)}
    for who, rows in (("ours", ours), ("baseline", base)):
        good = {}
        for r in rows:
            if r["level"] in levels:
                if r.get("error") or r["level"] in good:
                    good[r["level"]] = (
                        None  # an error or a second run of a level spoils it
                    )
                else:
                    good[r["level"]] = bool(r["finished"])
        if any(good.get(lv) is None for lv in levels):
            missing = [lv for lv in levels if good.get(lv) is None]
            return {
                **out,
                "verdict": "NO VERDICT",
                "why": f"{who}: no single clean run on {len(missing)} level(s)",
                "missing": missing,
            }
        out[f"{who}_finished"] = sum(good[lv] for lv in levels)
    ok = (
        out["ours_finished"] >= NEED_FINISHED
        and out["ours_finished"] - out["baseline_finished"] >= NEED_MORE_THAN_BASELINE
    )
    return {**out, "verdict": "PASS" if ok else "FAIL"}


def main() -> None:
    import play

    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("baseline")
    ap.add_argument("--split", default="final", choices=["practice", "final"])
    a = ap.parse_args()
    print(
        json.dumps(
            verdict(runs(a.ours), runs(a.baseline), play.split_levels()[a.split])
        )
    )


if __name__ == "__main__":
    main()
