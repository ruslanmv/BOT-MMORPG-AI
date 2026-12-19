"""G09: run the BotRoute OpenTTD AI (official NoAI interface) on new random maps, headless.

Development only (docs/g09-openttd-route.md). OpenTTD 13 + OpenGFX come from apt and are never
redistributed. Each run gets its own temporary personal folder with the AI script, a config
(towns joined by public roads) and ``scripts/game_start.scr`` that starts the AI. The null video
driver runs the game as fast as the CPU allows for a fixed number of ticks, then exits.

    python3 devtools/sim_games/ottd_route.py --seeds 1000-1009 --controllers planner,random,idle
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

OPENTTD = shutil.which("openttd") or "/usr/games/openttd"
AI_DIR = Path(__file__).resolve().parent / "ottd_ai" / "BotRoute"
MODES = {"idle": 0, "planner": 1, "random": 2}
TICKS_PER_DAY = 74
YEARS = 3
CONFIG = """[difficulty]
max_no_competitors = 1
[game_creation]
starting_year = 1990
map_x = 8
map_y = 8
build_public_roads = 2
[gui]
autosave = off
"""
MONTH = re.compile(
    r"BOTSTAT month (\d+)-(\d+) bank=(-?\d+) loan=(\d+) vehicles=(\d+) profit_this_year=(-?\d+)"
)


def parse_seeds(text: str) -> list[int]:
    out: list[int] = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def run_one(seed: int, controller: str, max_buses: int = 5) -> dict:
    with tempfile.TemporaryDirectory(prefix="ottd-route-") as tmp:
        root = Path(tmp)
        shutil.copytree(AI_DIR, root / "ai" / "BotRoute")
        (root / "scripts").mkdir()
        (root / "scripts" / "game_start.scr").write_text(
            f"start_ai BotRoute mode={MODES[controller]},max_buses={max_buses}\n"
        )
        (root / "cfg.cfg").write_text(CONFIG)
        ticks = YEARS * 366 * TICKS_PER_DAY
        proc = subprocess.run(
            [
                OPENTTD,
                "-v",
                f"null:ticks={ticks}",
                "-s",
                "null",
                "-m",
                "null",
                "-c",
                str(root / "cfg.cfg"),
                "-g",
                "-G",
                str(seed),
                "-d",
                "script=4",
            ],
            capture_output=True,
            text=True,
            timeout=1800,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin"},
        )
    log = proc.stdout + proc.stderr
    notes = [
        ln.split("BOTSTAT ", 1)[1]
        for ln in log.splitlines()
        if "BOTSTAT" in ln and "month" not in ln
    ]
    months = [tuple(int(x) for x in m.groups()) for m in MONTH.finditer(log)]
    last = [m for m in months if m[0] == 1990 + YEARS - 1]
    if not last:
        return {
            "seed": seed,
            "controller": controller,
            "error": "no month log for the last year",
            "notes": notes,
        }
    y, mo, bank, loan, veh, profit = last[-1]
    return {
        "seed": seed,
        "controller": controller,
        "last_month": f"{y}-{mo}",
        "cash": bank - loan,
        "bank": bank,
        "loan": loan,
        "vehicles": veh,
        "profit_last_year": profit,
        "notes": notes,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", required=True)
    p.add_argument("--controllers", default="planner,random,idle")
    p.add_argument("--out", help="write the results as JSON")
    a = p.parse_args()
    rows = []
    for seed in parse_seeds(a.seeds):
        for c in a.controllers.split(","):
            r = run_one(seed, c)
            print(json.dumps(r), flush=True)
            rows.append(r)
    summary = {}
    for c in a.controllers.split(","):
        cash = [r["cash"] for r in rows if r["controller"] == c and "cash" in r]
        summary[c] = {
            "maps": len(cash),
            "mean_cash": round(sum(cash) / len(cash)) if cash else None,
        }
    print(json.dumps({"summary": summary}, indent=1))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"rows": rows, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
