"""The verdict of docs/endless-sky-duel-task.md, counted from saved duels (whole numbers only).

    python3 devtools/endless_sky/compare.py pilot.jsonl assist.jsonl idle.jsonl
Refuses a verdict ("NO VERDICT") unless every player has exactly one error-free duel for each final pairing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

NEED_WINS = 12  # of 20
NEED_MORE_THAN_ASSIST = 4


def load(path: str) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def wins(rows: list[dict], duels: list[tuple[str, str]]) -> int | None:
    got: dict = {}
    for r in rows:
        k = (r["rival"], r["system"])
        if k in duels:
            got[k] = None if (r.get("error") or k in got) else r["result"] == "won"
    if any(got.get(k) is None for k in duels):
        return None
    return sum(got[k] for k in duels)


def verdict(
    pilot: list[dict],
    assist: list[dict],
    idle: list[dict],
    duels: list[tuple[str, str]],
) -> dict:
    counts = {
        "pilot": wins(pilot, duels),
        "assist": wins(assist, duels),
        "idle": wins(idle, duels),
    }
    out = {"duels": len(duels), **{f"{k}_wins": v for k, v in counts.items()}}
    if None in counts.values():
        return {
            **out,
            "verdict": "NO VERDICT",
            "why": "a player lacks one clean duel for every pairing",
        }
    p = counts["pilot"]
    ok = (
        p >= NEED_WINS
        and p - counts["assist"] >= NEED_MORE_THAN_ASSIST
        and p > counts["idle"]
    )
    return {**out, "verdict": "PASS" if ok else "FAIL"}


def final_duels() -> list[tuple[str, str]]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import duel

    return [(r, s) for r in duel.FINAL_RIVALS for s in duel.FINAL_SYSTEMS]


if __name__ == "__main__":
    print(
        json.dumps(
            verdict(
                load(sys.argv[1]), load(sys.argv[2]), load(sys.argv[3]), final_duels()
            )
        )
    )
