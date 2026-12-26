"""Practice or final matches as a table: report.json and report.csv, one line for each player.
python devtools/xonotic_fighter/report.py --matches <folder>/matches.jsonl --out <folder>"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def table(rows: list) -> list:
    out = []
    for p in dict.fromkeys(r["player"] for r in rows):
        mine = [r for r in rows if r["player"] == p]
        minutes, kills = sum(r["minutes"] for r in mine), sum(r["kills"] for r in mine)
        deaths = sum(r["deaths"] for r in mine)
        enemy, ally = sum(r["hurt_enemies"] for r in mine), sum(r["hurt_allies"] for r in mine)  # fmt: skip
        out.append({
            "player": p, "matches": len(mine), "minutes": minutes, "kills": kills, "deaths": deaths,
            "kills_for_each_death": round(kills / max(1, deaths), 2), "kills_a_minute": round(kills / max(minutes, 1e-9), 2),
            "team_kills": sum(r["team_kills"] for r in mine), "hurt_enemies": enemy, "hurt_allies": ally,
            "damage_on_allies": round(ally / (enemy + ally), 3) if enemy + ally else None,
            "answer_ms_middle": sorted(r["answer_ms"][0] for r in mine)[len(mine) // 2],
            "answer_ms_p95_worst": max(r["answer_ms"][1] for r in mine),
            "keys_let_go": sum(r["keys_let_go"] for r in mine),
        })  # fmt: skip
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--matches", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    lines = table([json.loads(x) for x in a.matches.read_text().splitlines() if x.strip()])  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(lines, indent=1))
    with (a.out / "report.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(lines[0]) if lines else ["player"])
        w.writeheader()
        w.writerows(lines)
    for x in lines:
        print(json.dumps(x))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
