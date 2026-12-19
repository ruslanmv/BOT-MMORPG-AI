"""Two bots share one Neural MMO world (docs/neural-mmo-task.md).

    .dev-data/sims/venv-nmmo/bin/python devtools/nmmo/arena.py --a survivor --b forager \
        --seeds 1-20 [--out results.jsonl]

Half the 128 players run bot A and half bot B (even/odd ids, swapped on the second run of each
seed). Score: ticks survived per player (capped at the horizon), averaged per bot.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS  # noqa: E402


def seeds_of(spec: str) -> list[int]:
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def play(nmmo, a: str, b: str, seed: int, a_parity: int) -> dict:
    env = nmmo.Env()
    obs, _ = env.reset(seed=seed)
    bots, side = {}, {}
    for aid in env.possible_agents:
        name = a if aid % 2 == a_parity else b
        side[aid] = "a" if name == a and aid % 2 == a_parity else "b"
        bots[aid] = BOTS[name](aid, seed * 1000 + aid)
    life = {aid: 0 for aid in env.possible_agents}
    horizon = env.config.HORIZON
    tick = 0
    while env.agents and tick < horizon:
        actions = {aid: bots[aid].act(obs[aid]) for aid in env.agents if aid in obs}
        obs, _r, term, trunc, _ = env.step(actions)
        tick += 1
        for aid in env.agents:
            life[aid] = tick
    mean = {s: sum(life[k] for k in life if side[k] == s) / sum(1 for k in life if side[k] == s)
            for s in ("a", "b")}  # fmt: skip
    return {
        "ticks": tick,
        "mean_life_a": round(mean["a"], 1),
        "mean_life_b": round(mean["b"], 1),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--a", required=True, choices=sorted(BOTS))
    p.add_argument("--b", required=True, choices=sorted(BOTS))
    p.add_argument("--seeds", required=True)
    p.add_argument("--out")
    args = p.parse_args()
    if args.out:
        args.out = os.path.abspath(args.out)
    os.chdir(tempfile.mkdtemp(prefix="nmmo-"))  # nmmo writes generated maps into ./maps
    import nmmo

    out = open(args.out, "a") if args.out else None
    rows = []
    for seed in seeds_of(args.seeds):
        for parity in (0, 1):
            r = play(nmmo, args.a, args.b, seed, parity)
            row = {"seed": seed, "a": args.a, "b": args.b, "a_parity": parity, **r,
                   "a_won": r["mean_life_a"] > r["mean_life_b"]}  # fmt: skip
            rows.append(row)
            if out:
                out.write(json.dumps(row) + "\n")
                out.flush()
    la = sum(r["mean_life_a"] for r in rows) / len(rows)
    lb = sum(r["mean_life_b"] for r in rows) / len(rows)
    print(json.dumps({"a": args.a, "b": args.b, "games": len(rows),
                      "a_wins": sum(r["a_won"] for r in rows), "mean_life_a": round(la, 1),
                      "mean_life_b": round(lb, 1), "ratio": round(la / max(lb, 1e-9), 3)}))  # fmt: skip


if __name__ == "__main__":
    main()
