"""The teacher: it tries moves in a copy of the game, looks what happens, and goes back.

The game's own program is the crystal ball, so no rules about SuperTux are written here:
further right is good, being lost is bad. It is far too slow and too clever to be the player.
Its games are the lessons for the neural network.

    python -m devtools.supertux_player.search practice OUT_FOLDER MINUTES [SEED]
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .levels import levels
from .world import MOVES, World

AHEAD, KEEP = 44, 6  # look 2.75 s ahead, then keep the first 0.4 s of the best idea
ODDS = np.array([1, 4, 8, 5, 10, 2, 2, 2, 0.5])
ODDS = ODDS / ODDS.sum()


def idea(rng, last):
    """A random plan: a few moves, each held for a moment."""
    plan, move = [], last
    while len(plan) < AHEAD:
        if plan or rng.random() < 0.7:
            move = int(rng.choice(len(MOVES), p=ODDS))
        plan += [move] * int(rng.integers(2, 14))
    return plan[:AHEAD]


def worth(w, plan, best):
    """Play a plan in the copy: how much closer to the finish, and is Tux still fine at the end?"""
    near, when = best, 0
    for k, move in enumerate(plan):
        f, _ = w.act(MOVES[move])
        if f["state"] > 0:
            return 1e6 - k
        if f["state"] < 0:
            return best - near - 2000 + k
        if f["to_go"] < near:
            near, when = f["to_go"], k
    # the same progress sooner is better; falling fast at the end is a risk
    return best - near - 0.02 * when - (2 if not f["ground"] and f["vy"] > 300 else 0)


def solve(name, seed=0, tries=14, limit=180.0):
    """Play one level with looking ahead. Returns the moves of the way it found."""
    w, rng = World(), np.random.default_rng(seed)
    begin, moves = time.time(), []
    try:
        f, _ = w.load(name, seed)
        start = best = top = f["to_go"]
        if start > 1e8:
            return dict(level=name, seed=seed, end="no way known", way=0.0, seconds=0, took=0, moves=[])
        last, idle, good, longest = 2, 0, None, []
        saved = []  # moments to go back to when everything ahead is deadly
        while time.time() - begin < limit:
            plans = [idea(rng, last) for _ in range(tries * (1 + min(idle, 4)))]
            plans += [[2] * AHEAD, [4] * AHEAD] + ([good[KEEP:] + [2] * KEEP] if good else [])
            points = []
            for plan in plans:
                w.save()
                points.append(worth(w, plan, best))
                w.back()
            k = int(np.argmax(points))
            dead_end = points[k] < -500 or idle > 12
            if dead_end and len(saved) > 1:
                # go back a little and try something else
                for _ in range(min(len(saved) - 1, int(rng.integers(2, 12)))):
                    w.back()
                    moves, best, f = saved.pop()
                good, idle = None, 2
                continue
            good = plans[k]
            saved.append((list(moves), best, f))
            w.save()
            before = best
            for move in good[:KEEP]:
                f, _ = w.act(MOVES[move])
                moves.append(move)
                best = min(best, f["to_go"])
                if f["state"]:
                    break
            last = moves[-1]
            idle = 0 if best < before - 0.5 else idle + 1
            if best < top:
                top, longest = best, list(moves)
            if f["state"] > 0:
                longest = moves
                break
            if len(saved) > 60:  # too many copies waiting: start again from the front, same moves
                w.close()
                w = World()
                w.load(name, seed)
                saved = []
                for n, move in enumerate(moves):
                    if n > len(moves) - 20 * KEEP and (len(moves) - n) % KEEP == 0:
                        saved.append((moves[:n], best, f))
                        w.save()
                    f, _ = w.act(MOVES[move])
        end = "finish" if f["state"] > 0 else "not yet"
        return dict(
            level=name, seed=seed, end=end, way=1.0 if f["state"] > 0 else round(1 - top / start, 3),
            seconds=round(len(longest) / 16, 1), took=round(time.time() - begin), moves=longest,
        )  # fmt: skip
    except (RuntimeError, BrokenPipeError):
        return dict(level=name, seed=seed, end="broken", way=0.0, seconds=0, took=0, moves=[])
    finally:
        w.close()


def main(part, out, minutes, seed=0):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        jobs = []
        for n in levels(part):
            done = out / (n.replace("/", "__") + f"__{seed}.json")
            if not done.exists() or json.loads(done.read_text())["end"] != "finish":
                jobs.append(pool.submit(solve, n, seed, 14, minutes * 60))
        for job in jobs:
            r = job.result()
            file = out / (r["level"].replace("/", "__") + f"__{seed}.json")
            if not file.exists() or json.loads(file.read_text())["way"] <= r["way"]:
                file.write_text(json.dumps(r))
            print({k: v for k, v in r.items() if k != "moves"}, flush=True)


if __name__ == "__main__":
    if sys.argv[1] != "practice":
        raise SystemExit("the teacher may only look at practice levels")
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]), int((sys.argv + ["0"])[4]))
