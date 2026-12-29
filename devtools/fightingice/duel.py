"""DareFightingICE matches: our fighter (or the probe) vs a built-in AI, through pyftg 2.1.1 (gRPC), headless.

Starts the game (xvfb, --grpc-auto, normal speed unless --fast), plays --games games with our AI as P1 and the same number
as P2, and writes one JSON line per round (winner from the remaining HP). Docs: docs/fightingice-task.md.

    .dev-data/sims/venv-ftg/bin/python devtools/fightingice/duel.py --ours fighter --vs MctsAi23i --games 2 --fast --out r.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
GAME = (
    HERE.parents[1]
    / ".dev-data"
    / "sims"
    / "fightingice"
    / "game"
    / "DareFightingICE-6.3"
)
CP = "FightingICE.jar:./lib/*:./lib/lwjgl/*:./lib/lwjgl/natives/linux/amd64/*:./lib/grpc/*"


def make(name: str):
    if name == "fighter":
        from fighter import Fighter

        return Fighter("BotMMO")
    from probe import Probe

    return Probe()


class Recorder:
    """Wraps an AI to record each round's remaining HP (as seen by that AI: [P1, P2])."""

    def __init__(self, ai, rows):
        self.ai, self.rows = ai, rows

    def __getattr__(self, k):
        return getattr(self.ai, k)

    def round_end(self, rr):
        self.rows.append(list(rr.remaining_hps))
        return self.ai.round_end(rr)


async def play(ours: str, vs: str, games: int, ours_p1: bool, port: int) -> list:
    from pyftg.grpc.asyncio.gateway import Gateway

    rows: list = []
    ai = make(ours)
    rec = type(
        "Rec",
        (type(ai),),
        {
            "round_end": lambda self, rr: (
                rows.append(list(rr.remaining_hps)),
                type(ai).round_end(self, rr),
            )[1]
        },
    )
    agent = rec.__new__(rec)
    agent.__dict__.update(ai.__dict__)
    g = Gateway(port=port)
    g.register_ai(agent.name(), agent)
    if vs == "Probe":  # the frozen probe is a Python AI too
        from probe import Probe

        g.register_ai("Probe", Probe())
    names = [agent.name(), vs] if ours_p1 else [vs, agent.name()]
    await g.run_game(["ZEN", "ZEN"], names, games)
    await g.close()
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ours", default="fighter", choices=["fighter", "probe"])
    ap.add_argument("--vs", default="MctsAi23i", help="a built-in AI name, or Probe")
    ap.add_argument("--games", type=int, default=1, help="games per side")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    sha = hashlib.sha256(
        (HERE / ("fighter.py" if a.ours == "fighter" else "probe.py")).read_bytes()
    ).hexdigest()[:16]
    for ours_p1 in (True, False):
        flags = [
            "--limithp",
            "400",
            "400",
            "--disable-window",
            "--mute",
            "--grey-bg",
            "--grpc-auto",
        ] + (["--fastmode"] if a.fast else [])
        game = subprocess.Popen(["xvfb-run", "-a", "-s", "-screen 0 1280x720x24", "java", "-cp", CP, "Main", *flags],
                                cwd=GAME, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(12)
        try:
            rows = asyncio.run(play(a.ours, a.vs, a.games, ours_p1, 50051))
        finally:
            game.terminate()
            subprocess.run(["pkill", "-f", "FightingICE.jar"], check=False)
            time.sleep(2)
        for i, hp in enumerate(rows):
            mine, theirs = (hp[0], hp[1]) if ours_p1 else (hp[1], hp[0])
            row = {"ours": a.ours, "vs": a.vs, "ours_p1": ours_p1, "round": i + 1, "hp_ours": mine, "hp_vs": theirs,
                   "ours_won": mine > theirs, "draw": mine == theirs, "fast": a.fast, "script_sha256": sha}  # fmt: skip
            print(json.dumps(row), flush=True)
            if a.out:
                with open(a.out, "a") as f:
                    f.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
