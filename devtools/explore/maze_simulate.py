"""Test the memory without the game: noisy senses on maze layouts, with and without memory (docs/explore-engine.md).

NOT a result of the engine: no pictures, no walking. It only answers "do the map and the choices work, and does memory
help?" before the slow parts are built. Development seeds only; the final's seeds are refused.

    python devtools/explore/maze_simulate.py --seeds 31001-31100
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from maze import Maze, edge  # noqa: E402
from maze_memory import BACK, STEP, Memory  # noqa: E402


class Senses:
    """What a cell looks like: some cells share one look (alike places), every glance differs a little."""

    def __init__(
        self,
        m: Maze,
        rnd: np.random.Generator,
        looks=0.5,
        noise=0.35,
        drift=0.08,
        dims=64,
    ):
        cells = m.cells()
        looks_n = max(2, int(len(cells) * looks))
        base = rnd.normal(size=(looks_n, dims))
        self.look = {
            c: base[rnd.integers(looks_n)] + 0.25 * rnd.normal(size=dims) for c in cells
        }
        self.m, self.rnd, self.noise, self.drift, self.dims = m, rnd, noise, drift, dims

    def see(self, c):
        return self.look[c] + self.noise * self.rnd.normal(size=self.dims)

    def moved(self, d):
        return np.array(STEP[d]) + self.drift * self.rnd.normal(size=2)

    def openings(self, c):
        return [
            d
            for d, (dx, dy) in enumerate(STEP)
            if (c[0] + dx, c[1] + dy) in self.m.open(c)
        ]


def run(seed: int, memory: bool, block: bool = False, steps: int = 150) -> dict:
    """Explore from an empty map; a destination picture comes after 40 corridors. True cells only judge the run."""
    if 37000 <= seed < 38000:
        raise SystemExit("37xxx are the final's mazes: never used in development")
    m = Maze(seed)
    s, rnd = Senses(m, np.random.default_rng(seed)), random.Random(seed)
    shut = {m.reroute_edge()} if block else set()
    if shut == {None}:
        return {"seed": seed, "skip": "no other way"}
    mem, here, last, goal_on, rerouted = Memory(), m.start, None, False, False
    mem.arrive(s.see(here), s.openings(here), (0, 0))
    for k in range(steps):
        if k == 40:
            goal_on = True
            mem.set_goal(s.see(m.goal))
        if goal_on and here == m.goal:
            return {
                "seed": seed,
                "reached": True,
                "corridors": k,
                "places": len(mem.places),
                "blocked_met": rerouted,
            }
        if memory:
            d, _why = mem.decide()
            if (
                d is None
            ):  # it believes it has arrived or seen everything, but it has not: a failure
                break
        else:  # the same senses without a map: any open way, not straight back unless it must
            ways = [
                w for w in s.openings(here) if last is None or w != BACK[last]
            ] or s.openings(here)
            d = rnd.choice(ways)
        n = (here[0] + STEP[d][0], here[1] + STEP[d][1])
        mem.leave(d)
        if n not in m.open(here) or (goal_on and edge(here, n) in shut):
            rerouted = rerouted or n in m.open(here)
            mem.blocked()
            last = None
            continue
        here, last = n, d
        mem.arrive(s.see(here), s.openings(here), s.moved(d))
    return {
        "seed": seed,
        "reached": False,
        "places": len(mem.places),
        "blocked_met": rerouted,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", default="31001-31100")
    a = ap.parse_args(argv)
    lo, hi = map(int, a.seeds.split("-"))
    for block in (False, True):
        for memory in (True, False):
            r = [
                x
                for x in (run(sd, memory, block) for sd in range(lo, hi + 1))
                if "skip" not in x
            ]
            ok = [x for x in r if x["reached"]]
            print(json.dumps({"test": "blocked way" if block else "navigation", "memory": memory, "reached": len(ok), "of": len(r),
                              "corridors_mean": round(float(np.mean([x["corridors"] for x in ok])), 1) if ok else None,
                              "met_the_block": sum(x["blocked_met"] for x in r)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
