"""Stress the explore engine's memory harder than maze_simulate.py does (no game, made-up senses, development seeds).

Reports what the plain simulation leaves out: rerouting counted only where the blocked corridor was really met, eyes
that miss or invent an open way (one glance or two), bigger mazes, places merged or split by mistake, how a failed run
ended, and the time per decision. NOT a result of the engine: no pictures, no walking.

    python devtools/explore/maze_stress.py --seeds 31001-31100
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maze_simulate as simulate  # noqa: E402
from maze import Maze, edge  # noqa: E402
from maze_memory import STEP, Memory  # noqa: E402


class Noisy(simulate.Senses):
    """The made-up senses, with eyes that sometimes miss an open way or see one that is not there."""

    def __init__(self, *a, miss=0.0, false=0.0, glances=1, **kw):
        super().__init__(*a, **kw)
        self.miss, self.false, self.glances = miss, false, glances

    def openings(self, c):
        true = super().openings(c)
        if not (self.miss or self.false):
            return true
        seen = set()
        for _ in range(self.glances):  # a way counts as open if any glance says so
            for d in range(4):
                p = self.rnd.random()
                if (p >= self.miss) if d in true else (p < self.false):
                    seen.add(d)
        return sorted(seen)


def go(
    seed: int,
    block: bool = False,
    steps: int = 150,
    cols: int = 7,
    goal_at: int = 40,
    **senses,
) -> Optional[dict]:
    """One run with memory, like maze_simulate.run, but it also keeps the truth about every place for the report."""
    if 37000 <= seed < 38000:
        raise SystemExit("37xxx are the final's mazes: never used in development")
    m = Maze(seed, cols=cols, rows=cols)
    s = Noisy(m, np.random.default_rng([seed, 0]), **senses)
    shut = {m.reroute_edge()} if block else set()
    if shut == {None}:
        return None
    mem, here, goal_on, met, end = Memory(), m.start, False, False, "out of time"
    truth, spent = {}, []
    truth.setdefault(mem.arrive(s.see(here), s.openings(here), (0, 0)), set()).add(here)
    for k in range(steps):
        if k == goal_at:
            goal_on = True
            mem.set_goal(s.see(m.goal))
        if goal_on and here == m.goal:
            end = "arrived"
            break
        t = time.perf_counter()
        d, _why = mem.decide()
        spent.append(time.perf_counter() - t)
        if d is None:
            end = "gave up"
            break
        n = (here[0] + STEP[d][0], here[1] + STEP[d][1])
        mem.leave(d)
        if n not in m.open(here) or (goal_on and edge(here, n) in shut):
            met = met or n in m.open(here)
            mem.blocked()
            continue
        here = n
        t = time.perf_counter()
        i = mem.arrive(s.see(here), s.openings(here), s.moved(d))
        spent[-1] += time.perf_counter() - t
        truth.setdefault(i, set()).add(here)
    cells = [c for v in truth.values() for c in v]
    return {
        "end": end,
        "met": met,
        "merged": sum(
            len(v) > 1 for v in truth.values()
        ),  # one place on the map, several in truth
        "split": len(cells) - len(set(cells)),  # one true place, several on the map
        "ms": 1000 * float(np.mean(spent)) if spent else 0.0,
        "ms_worst": 1000 * max(spent) if spent else 0.0,
    }


def row(case: str, seeds, **kw) -> dict:
    r = [x for x in (go(sd, **kw) for sd in seeds) if x]
    out = {
        "case": case,
        "reached": sum(x["end"] == "arrived" for x in r),
        "of": len(r),
        "gave_up": sum(x["end"] == "gave up" for x in r),
        "out_of_time": sum(x["end"] == "out of time" for x in r),
        "runs_with_a_wrong_merge": sum(x["merged"] > 0 for x in r),
        "runs_with_a_split_place": sum(x["split"] > 0 for x in r),
        "ms_per_decision": round(float(np.mean([x["ms"] for x in r])), 3),
        "ms_worst": round(max(x["ms_worst"] for x in r), 2),
    }
    if kw.get("block"):
        met = [x for x in r if x["met"]]
        out["met_the_block"] = len(met)
        out["reached_after_meeting_it"] = sum(x["end"] == "arrived" for x in met)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", default="31001-31100")
    a = ap.parse_args(argv)
    lo, hi = map(int, a.seeds.split("-"))
    seeds, half = range(lo, hi + 1), range(lo, lo + (hi - lo + 1) // 2)
    big = {"cols": 14, "steps": 600, "goal_at": 160}
    cases = [
        ("normal", seeds, {}),
        ("a way is blocked", seeds, {"block": True}),
        ("eyes miss an open way 2%", seeds, {"miss": 0.02}),
        ("eyes miss an open way 5%", seeds, {"miss": 0.05}),
        ("eyes miss an open way 10%", seeds, {"miss": 0.10}),
        ("miss 5%, two glances", seeds, {"miss": 0.05, "glances": 2}),
        ("miss 10%, two glances", seeds, {"miss": 0.10, "glances": 2}),
        ("eyes invent an open way 10%", seeds, {"false": 0.10}),
        ("position drift twice as big", seeds, {"drift": 0.16}),
        ("position drift three times as big", seeds, {"drift": 0.24}),
        ("pictures match worse", seeds, {"noise": 0.6}),
        ("10x10 maze", half, {"cols": 10, "steps": 300, "goal_at": 80}),
        ("14x14 maze", half, big),
        ("14x14 maze, a way is blocked", half, {**big, "block": True}),
    ]
    for case, sd, kw in cases:
        print(json.dumps(row(case, sd, **kw)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
