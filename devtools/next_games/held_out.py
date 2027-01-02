"""Held-out games: we build no AI for them, so that one day an AI can meet a game it never saw (owner, 2027-01-01).

One free game in five, chosen by a fixed rule and never by taste:

    int(sha256("held-out-2027:" + game_id), 16) % 5 == 0

- For these games: no training, no tuning, no trying out of players. Writing down the task and the pass rule is fine.
- They do not count towards the 100 playable AIs.
- The first 100 games of the list: only the untouched, free ones took part; the result is FIRST below and never changes.
- Every game added later goes through the rule in the moment it is added. No second draw.

    python3 devtools/next_games/held_out.py [GAME_ID]
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = 100  # so many games were on the list when the rule began
FIRST = (
    "colosseum-airsim", "dungeon-crawl-stone-soup", "gym-pybullet-drones", "hypersomnia", "ogs-go-bot",
    "openra", "rigs-of-rods", "simutrans", "unciv", "unvanquished",
)  # fmt: skip


def rule(game_id: str) -> bool:
    return int(hashlib.sha256(f"held-out-2027:{game_id}".encode()).hexdigest(), 16) % 5 == 0


def held_out(game_id: str) -> bool:
    old = list(json.loads((HERE / "game_ids.json").read_text(encoding="utf-8")).values())[:OLD]
    return game_id in FIRST if game_id in old else rule(game_id)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(sys.argv[1], "is held out: build no AI for it" if held_out(sys.argv[1]) else "is free to build")
    else:
        ids = json.loads((HERE / "game_ids.json").read_text(encoding="utf-8")).values()
        print("\n".join(i for i in ids if held_out(i)))
