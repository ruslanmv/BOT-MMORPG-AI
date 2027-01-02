"""Run the player on many levels at once (practice levels only, unless final.py calls it).

python practice.py --data DATA --player PLAYER [--packs easy medium] [--levels easy/maze] [--seeds 1] [--straight] [--procs 4] [--out FILE] [-- more options]
DATA is the folder data/ of the Neverball source with the levels built (make sols).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from levels import split


def facts(data: Path, level: str) -> tuple[float, int]:
    """Time limit in seconds and coins needed, from the level's own text."""
    pack, name = level.split("/")
    head = (
        (data / f"map-{pack}" / f"{name}.map")
        .read_text(encoding="latin1")
        .split("brush 0")[0]
    )

    def number(key):
        m = re.search(rf'"{key}" "(\d+)"', head)
        return int(m[1]) if m else 0

    return number("time") / 100, number("goal")


def play(data: Path, player: Path, level: str, seed: int, more=(), out=None) -> dict:
    seconds, coins = facts(data, level)
    cmd = [
        str(player.resolve()),
        f"map-{level}.sol",
        "--time",
        str(seconds),
        "--coins",
        str(coins),
        "--seed",
        str(seed),
        *more,
    ]
    if out:
        cmd += ["--out", str(out)]
    try:
        r = subprocess.run(cmd, cwd=data, capture_output=True, text=True, timeout=3000)
        row = (
            json.loads(r.stdout.strip().split("\n")[-1])
            if r.returncode == 0
            else {"done": 0, "why": f"crash {r.returncode}"}
        )
    except subprocess.TimeoutExpired:
        row = {"done": 0, "why": "too slow"}
    return {"level": level, "seed": seed, **row}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--player", type=Path, required=True)
    ap.add_argument("--packs", nargs="*")
    ap.add_argument("--levels", nargs="*")
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--straight", action="store_true")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", type=Path)
    a, more = ap.parse_known_args()
    allowed = split()[0]
    jobs = [
        x
        for x in allowed
        if (not a.packs or x.split("/")[0] in a.packs)
        and (not a.levels or x in a.levels)
    ]
    if a.levels and set(a.levels) - set(allowed):
        raise SystemExit(
            "not practice levels: " + " ".join(set(a.levels) - set(allowed))
        )
    if a.packs:
        jobs.sort(key=lambda x: a.packs.index(x.split("/")[0]))
    more = [m for m in more if m != "--"] + (["--straight"] if a.straight else [])
    rows = []

    def one(j):
        row = play(a.data, a.player, *j, more)
        rows.append(row)
        if a.out:
            with a.out.open("a") as f:
                f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(one, [(x, s) for s in range(1, a.seeds + 1) for x in jobs]))
    rows.sort(key=lambda r: jobs.index(r["level"]))
    for r in rows:
        print(
            f"{r['level']:22} {'DONE' if r['done'] else r['why']:5} {r.get('seconds', 0):6} s  coins {r.get('coins')}/{r.get('need')} open {r.get('goal_open')}  think {r.get('think_ms')} ms"
        )
    won = [
        x for x in jobs if 2 * sum(r["done"] for r in rows if r["level"] == x) > a.seeds
    ]
    print(
        f"done: {len(won)} of {len(jobs)} levels ({sum(r['done'] for r in rows)} of {len(rows)} tries)"
    )


if __name__ == "__main__":
    main()
