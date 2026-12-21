"""Battle for Wesnoth faction picker (docs/wesnoth-faction-picker.md), development only.

Wesnoth (GPL-2.0+, apt ``wesnoth``) is never redistributed. Each game runs headless with the
game's own AI on both sides and logs the winner through the ``ai/testing`` log channel.

    python3 devtools/sim_games/wes_picker.py play --maps The_Freelands,Hamlets --out runs/wes-train.jsonl
    python3 devtools/sim_games/wes_picker.py judge --train runs/wes-train.jsonl --test runs/wes-test.jsonl
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import subprocess
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WESNOTH = "/usr/games/wesnoth"
FACTIONS = [
    "Drakes",
    "Knalgan Alliance",
    "Loyalists",
    "Northerners",
    "Rebels",
    "Undead",
]
TURNS = 30
WINNER = re.compile(r"WINNER: (\d+)")
END = re.compile(r"GAME_END_TURN: (\d+)")


def scenario_id(name: str) -> str:
    return "multiplayer_" + name


def run_match(map_name: str, f1: str, f2: str, seed: int, timeout: int = 600) -> dict:
    """Side 1 plays f1, side 2 plays f2. winner: 0 = f1, 1 = f2, None = draw (turn limit)."""
    with tempfile.TemporaryDirectory(prefix="wes-") as home:
        t0 = time.time()
        cmd = [WESNOTH, "--nogui", "--multiplayer", "--era", "era_default",
               "--scenario", scenario_id(map_name), "--controller", "1:ai", "--controller", "2:ai",
               "--side", f"1:{f1}", "--side", f"2:{f2}", "--turns", str(TURNS),
               "--rng-seed", str(seed), "--nodelay", "--exit-at-end", "--log-info=ai/testing"]  # fmt: skip
        env = {
            "HOME": home,
            "XDG_RUNTIME_DIR": home,
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env=env,
        )
    log = proc.stdout + proc.stderr
    w, e = WINNER.search(log), END.search(log)
    winner = None if not w else (0 if w.group(1) == "1" else 1)
    return {"map": map_name, "p0": f1, "p1": f2, "seed": seed, "winner": winner,
            "end_turn": int(e.group(1)) if e else None, "wall_s": round(time.time() - t0, 1),
            "error": None if e else "no GAME_END_TURN in the log"}  # fmt: skip


def pairs():
    return list(itertools.permutations(FACTIONS, 2))


def score_table(rows):
    """{(faction, opponent): [points, games]}; a draw is half a point each. Errors are skipped."""
    t = defaultdict(lambda: [0.0, 0])
    for r in rows:
        if r.get("error"):
            continue
        a, b = r["p0"], r["p1"]
        t[(a, b)][1] += 1
        t[(b, a)][1] += 1
        if r["winner"] is None:
            t[(a, b)][0] += 0.5
            t[(b, a)][0] += 0.5
        else:
            t[(a, b) if r["winner"] == 0 else (b, a)][0] += 1
    return t


def rate(t, a, b):
    p, n = t.get((a, b), [0.0, 0])
    return p / n if n else 0.5


def train_picker(rows):
    t = score_table(rows)
    pick = {
        o: max((f for f in FACTIONS if f != o), key=lambda f: (rate(t, f, o), f))
        for o in FACTIONS
    }
    overall = {
        f: sum(rate(t, f, o) for o in FACTIONS if o != f) / (len(FACTIONS) - 1)
        for f in FACTIONS
    }
    fixed = max(FACTIONS, key=lambda f: (overall[f], f))
    return {
        "pick": pick,
        "fixed": fixed,
        "overall": {k: round(v, 3) for k, v in overall.items()},
    }


def judge(train_rows, test_rows):
    m = train_picker(train_rows)
    t = score_table(test_rows)
    picker = sum(rate(t, m["pick"][o], o) for o in FACTIONS) / len(FACTIONS)
    fixed = sum(rate(t, m["fixed"], o) for o in FACTIONS if o != m["fixed"]) / (
        len(FACTIONS) - 1
    )
    rnd = sum(rate(t, f, o) for o in FACTIONS for f in FACTIONS if f != o) / (
        len(FACTIONS) * (len(FACTIONS) - 1)
    )
    return {"model": m, "test": {"picker": round(picker, 3), "fixed": round(fixed, 3), "random": round(rnd, 3)},
            "pass": picker >= rnd + 0.10 and picker >= fixed, "gain_over_fixed": picker > fixed,
            "test_games": len(test_rows), "errors": sum(1 for r in test_rows if r.get("error"))}  # fmt: skip


def play(maps, out, seeds=(1, 2), workers=2):
    jobs = [(m, a, b, s) for m in maps for a, b in pairs() for s in seeds]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a") as f, ThreadPoolExecutor(workers) as ex:
        for r in ex.map(lambda j: run_match(*j), jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()


def load(path):
    return [json.loads(line) for line in open(path) if line.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("play")
    a.add_argument("--maps", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--workers", type=int, default=2)
    j = sub.add_parser("judge")
    j.add_argument("--train", required=True)
    j.add_argument("--test", required=True)
    args = p.parse_args()
    if args.cmd == "play":
        play(args.maps.split(","), args.out, workers=args.workers)
    else:
        print(json.dumps(judge(load(args.train), load(args.test)), indent=1))


if __name__ == "__main__":
    main()
