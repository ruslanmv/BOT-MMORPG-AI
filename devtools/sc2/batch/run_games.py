"""Run a planned set of StarCraft II games one by one, each with its own real-time limit.

Replaces the earlier per-map shell batches (sc2_design.sh / sc2_final*.sh): those gave each map
one shared time limit, so one long or stuck game cut off the rest of that map's games (round 2
lesson). Here every (map, race, seed) game runs in its own process; a game that exceeds the limit is
recorded as "no result" (not a win); games already in the output file are skipped, so a
stopped batch can simply be started again with the same arguments.

  SC2PATH=/home/user/StarCraftII .dev-data/sims/venv-sc2/bin/python devtools/sc2/batch/run_games.py \\
      --maps CyberForestLE,KingsCoveLE --difficulty Harder --seeds 1000,1001 --bot v2 \\
      --out docs/starcraft2-harder-results/final.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # devtools/sc2
RACES = ("Terran", "Zerg", "Protoss")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--maps", required=True)
    ap.add_argument("--races", default=",".join(RACES))
    ap.add_argument("--difficulty", required=True)
    ap.add_argument("--seeds", default="1000,1001")
    ap.add_argument("--bot", default="v2")
    ap.add_argument("--limit", type=int, default=1800, help="game seconds")
    ap.add_argument(
        "--wall", type=int, default=900, help="real seconds per game before 'no result'"
    )
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["difficulty"], r["map"], r["enemy_race"], r["seed"]))
    code = (f"import sys,json; sys.path.insert(0,{str(HERE)!r}); import duel; "
            "print('ROW'+json.dumps(duel.play(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])))")  # fmt: skip
    for m in a.maps.split(","):
        for race in a.races.split(","):
            for seed in (int(s) for s in a.seeds.split(",")):
                if (a.difficulty, m, race, seed) in done:
                    continue
                try:
                    p = subprocess.run([sys.executable, "-c", code, m, race, a.difficulty, str(seed), str(a.limit), a.bot],
                                       cwd="/tmp", env={**os.environ}, capture_output=True, text=True, timeout=a.wall)  # fmt: skip
                    rows = [x[3:] for x in p.stdout.splitlines() if x.startswith("ROW")]
                    row = json.loads(rows[-1]) if rows else None
                except subprocess.TimeoutExpired:
                    row = None
                if row is None:
                    row = {"bot": a.bot, "map": m, "enemy_race": race, "difficulty": a.difficulty, "seed": seed,
                           "result": f"no result (over {a.wall} s real time)", "won": False}  # fmt: skip
                    subprocess.run("pkill -f SC2_x64", shell=True)
                with out.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
