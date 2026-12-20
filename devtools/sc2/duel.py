"""StarCraft II games: our bot vs Blizzard's built-in AI, headless, one JSON line per game.

    SC2PATH=/home/user/StarCraftII .dev-data/sims/venv-sc2/bin/python devtools/sc2/duel.py \
        --maps AcropolisLE,ThunderbirdLE,TritonLE --difficulty Medium --repeats 1 --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

RACES = ("Terran", "Zerg", "Protoss")


def play(
    map_name: str,
    race: str,
    difficulty: str,
    seed: int,
    limit_s: int,
    bot_name: str = "v2",
) -> dict:
    from sc2 import maps
    from sc2.data import Difficulty, Race, Result
    from sc2.main import run_game
    from sc2.player import Bot, Computer

    if bot_name == "v3":
        import bots_v3

        bot = bots_v3.SkyFleetV3()
    else:
        import bots

        bot = bots.SkyFleet()
    t = time.time()
    result = run_game(
        maps.get(map_name),
        [
            Bot(Race.Protoss, bot),
            Computer(getattr(Race, race), getattr(Difficulty, difficulty)),
        ],
        realtime=False,
        game_time_limit=limit_s,
        random_seed=seed,
    )
    return {
        "bot": bot_name, "map": map_name, "enemy_race": race, "difficulty": difficulty, "seed": seed,
        "result": str(result).split(".")[-1], "won": result == Result.Victory,
        "game_seconds": round(bot.time, 1), "seconds": round(time.time() - t, 1),
    }  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--maps", required=True)
    ap.add_argument("--races", default=",".join(RACES))
    ap.add_argument("--difficulty", default="Medium")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, default=1800, help="game seconds (30 min)")
    ap.add_argument(
        "--bot", default="v2", choices=["v2", "v3"], help="v2 = round 1 frozen bot"
    )
    ap.add_argument("--out", required=True)
    o = ap.parse_args(argv)
    out = Path(o.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    wins = games = 0
    with out.open("a") as f:
        for m in o.maps.split(","):
            for race in o.races.split(","):
                for r in range(o.repeats):
                    row = play(m, race, o.difficulty, 1000 + r, o.limit, o.bot)
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    games += 1
                    wins += row["won"]
                    print(json.dumps(row), flush=True)
    print(json.dumps({"games": games, "wins": wins, "difficulty": o.difficulty}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
