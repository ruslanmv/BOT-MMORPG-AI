"""Play one game with the CommanderBot (teacher variant or a trained Commander) vs Blizzard's built-in AI and save
the decision log (imitation data) + a one-line result. Works in the sandbox (Linux package) and on the PC.

    SC2PATH=... .dev-data/sims/venv-sc2/bin/python devtools/sc2/commander/play.py --map AcropolisLE --race Terran \
        --difficulty Easy --seed 1 --teacher skyfleet --out .dev-data/sc2/commander/s0
    ... --model .dev-data/sc2/commander/v0          # the learned Commander instead of the teacher
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def model_policy(folder: str, temperature: float = 0.0, seed: int = 0):
    """The Commander's decisions: the most likely choice per head (temperature 0) or a sample (exploration)."""
    import torch

    import decisions as D
    import features as F
    import model as M

    net, _ = M.load(Path(folder))
    state = {"h": None}
    gen = torch.Generator().manual_seed(seed)

    def pick(v):
        if temperature <= 0:
            return int(v[0, -1].argmax())
        return int(
            torch.multinomial(
                torch.softmax(v[0, -1] / temperature, -1), 1, generator=gen
            )
        )

    def policy(snap):
        s, p = F.encode(snap)
        with torch.no_grad():
            logits, _v, state["h"] = net(
                torch.from_numpy(s)[None, None],
                torch.from_numpy(p)[None, None],
                state["h"],
            )
        return D.Decision.from_indices({k: pick(v) for k, v in logits.items()})

    return policy


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--map", required=True)
    ap.add_argument("--race", default="Terran", choices=["Terran", "Zerg", "Protoss"])
    ap.add_argument("--difficulty", default="Easy")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--teacher", default="skyfleet")
    ap.add_argument(
        "--model", help="a trained Commander folder (instead of the teacher)"
    )
    ap.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="sample the model's choices (exploration)",
    )
    ap.add_argument("--limit", type=int, default=1800)
    ap.add_argument("--realtime", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    from sc2 import maps
    from sc2.data import Difficulty, Race, Result
    from sc2.main import run_game
    from sc2.player import Bot, Computer

    import decisions as D
    from bot import CommanderBot

    policy = (
        model_policy(a.model, a.temperature, a.seed)
        if a.model
        else (lambda snap: D.teacher(snap, a.teacher))
    )
    log: list = []
    bot = CommanderBot(policy, log)
    t0 = time.time()
    result = run_game(maps.get(a.map), [Bot(Race.Protoss, bot), Computer(getattr(Race, a.race), getattr(Difficulty, a.difficulty))],
                      realtime=a.realtime, game_time_limit=a.limit, random_seed=a.seed)  # fmt: skip
    won = result == Result.Victory
    name = f"{a.map}-{a.race.lower()}-{a.difficulty.lower()}-s{a.seed}-{'model' if a.model else a.teacher}"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for row in log:
        row["won"] = (
            won  # every decision of the game gets the game's result (for the value head)
        )
    with gzip.open(out / f"{name}.decisions.jsonl.gz", "wt") as f:
        f.write("".join(json.dumps(r) + "\n" for r in log))
    res = {"map": a.map, "enemy_race": a.race, "difficulty": a.difficulty, "seed": a.seed,
           "policy": a.model or f"teacher:{a.teacher}", "result": str(result).split(".")[-1], "won": won,
           "game_seconds": round(bot.time, 1), "decisions": len(log), "seconds": round(time.time() - t0, 1)}  # fmt: skip
    with open(out / "games.jsonl", "a") as f:
        f.write(json.dumps(res) + "\n")
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
