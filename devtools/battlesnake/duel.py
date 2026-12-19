"""Battlesnake duels on the official local engine (docs/battlesnake-duel-task.md). Dev only.

python3 duel.py --engine <path>/battlesnake --seeds 1-200 --opponent safe --out duels.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORTS = {"random": 8101, "safe": 8102, "planner": 8103}


def parse_seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def start_snakes(kinds):
    procs = [subprocess.Popen([sys.executable, str(HERE / "snakes.py"), k, str(PORTS[k])],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for k in kinds]  # fmt: skip
    time.sleep(1.0)
    return procs


def play(engine, seed, a, b):
    """One game, a vs b; returns 1 (a wins), 0.5 (draw) or 0 (b wins), plus turns."""
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        out = f.name
    subprocess.run([engine, "play", "-W", "11", "-H", "11", "-t", "500", "-r", str(seed), "-o", out,
                    "-n", a, "-u", f"http://127.0.0.1:{PORTS[a]}", "-n", b, "-u", f"http://127.0.0.1:{PORTS[b]}"],
                   capture_output=True, timeout=300, check=False)  # fmt: skip
    lines = Path(out).read_text().strip().splitlines()
    os.unlink(out)
    end = json.loads(lines[-1])
    turns = len(lines) - 2
    if end.get("isDraw"):
        return 0.5, turns
    return (1.0 if end.get("winnerName") == a else 0.0), turns


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True)
    p.add_argument("--seeds", required=True)
    p.add_argument("--opponent", required=True, choices=["random", "safe"])
    p.add_argument("--out")
    a = p.parse_args()
    procs = start_snakes(["planner", a.opponent])
    rows = []
    try:
        for seed in parse_seeds(a.seeds):
            first, second = (
                ("planner", a.opponent) if seed % 2 == 0 else (a.opponent, "planner")
            )
            s, turns = play(a.engine, seed, first, second)
            score = s if first == "planner" else 1.0 - s
            rows.append({"seed": seed, "opponent": a.opponent, "planner_first": first == "planner",
                         "score": score, "turns": turns})  # fmt: skip
    finally:
        for pr in procs:
            pr.terminate()
    total = sum(r["score"] for r in rows) / len(rows)
    summary = {"opponent": a.opponent, "games": len(rows), "score": round(total, 3),
               "wins": sum(r["score"] == 1 for r in rows), "draws": sum(r["score"] == 0.5 for r in rows)}  # fmt: skip
    print(json.dumps(summary))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(
            "\n".join(json.dumps(r) for r in rows)
            + "\n"
            + json.dumps({"summary": summary})
            + "\n"
        )


if __name__ == "__main__":
    main()
