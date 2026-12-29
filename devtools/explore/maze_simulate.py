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


class Pictures(Senses):
    """The same, seen by the trained eyes in real recorded pictures of this maze; only the drift is made up."""

    def __init__(self, m: Maze, rnd, seen: dict, drift=0.08):
        self.m, self.rnd, self.drift, self.seen = m, rnd, drift, seen
        self.now = {}

    def see(self, c):
        # glance 0 of the destination is the picture handed to the player: it never sees that very picture again
        first = int(c == self.m.goal)
        self.now[c] = int(self.rnd.integers(first, self.seen["looks"].shape[1]))
        return self.seen["looks"][self.seen["row"][c], self.now[c]]

    def openings(self, c):
        return [
            d
            for d in range(4)
            if self.seen["open"][self.seen["row"][c], self.now.get(c, 0), d]
        ]

    def picture_of(self, c):
        """ONE picture of the destination, looking along an open way."""
        way = self.rnd.choice(
            [
                d
                for d, (dx, dy) in enumerate(STEP)
                if (c[0] + dx, c[1] + dy) in self.m.open(c)
            ]
        )
        return self.seen["looks"][self.seen["row"][c], 0].reshape(4, -1)[way]


def run(
    seed: int,
    memory: bool,
    block: bool = False,
    steps: int = 150,
    seen=None,
    drift=0.08,
    other=0,
    **mem_kw,
) -> dict:
    """Explore from an empty map; a destination picture comes after 40 corridors. True cells only judge the run."""
    if 37000 <= seed < 38000:
        raise SystemExit("37xxx are the final's mazes: never used in development")
    m = Maze(seed)
    rng, rnd = np.random.default_rng([seed, other]), random.Random(seed * 1000 + other)
    if (
        other
    ):  # the same maze, another start and destination, as far apart as Maze asks for
        m.start = rnd.choice(m.cells())
        far = m._dist(m.start)
        m.goal = rnd.choice([c for c in m.cells() if far[c] >= 0.5 * max(far.values())])
    s = Pictures(m, rng, seen, drift) if seen else Senses(m, rng, drift=drift)
    shut = {m.reroute_edge()} if block else set()
    if shut == {None}:
        return {"seed": seed, "skip": "no other way"}
    mem, here, last, goal_on, rerouted = Memory(**mem_kw), m.start, None, False, False
    mem.arrive(s.see(here), s.openings(here), (0, 0))
    for k in range(steps):
        if k == 40:
            goal_on = True
            mem.set_goal(s.picture_of(m.goal) if seen else s.see(m.goal))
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
            ways = [w for w in s.openings(here) if last is None or w != BACK[last]] or (
                s.openings(here) or list(range(4))
            )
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


def with_pictures(a) -> int:
    import torch

    import maze_eyes as E

    torch.set_num_threads(2)
    net = E.Eyes()
    net.load_state_dict(torch.load(a.eyes, weights_only=True))
    mazes = {}
    for d in E.load(a.data):
        looks, opened, _m = E.look(net, d)
        cells = list(map(tuple, d["cell"][:: 4 * d["takes"]].tolist()))
        mazes[d["seed"]] = {
            "looks": looks,
            "open": opened,
            "row": {c: i for i, c in enumerate(cells)},
        }
    kw = {"alike": a.alike, "goal_alike": a.goal_alike, "drift": a.drift}
    for block in (False, True):
        for memory in (True, False):
            r = [
                run(sd, memory, block, seen=v, other=k, **kw)
                for sd, v in mazes.items()
                for k in range(a.tries)
            ]
            r = [x for x in r if "skip" not in x]
            ok = [x for x in r if x["reached"]]
            print(json.dumps({"test": "blocked way" if block else "navigation", "memory": memory, "reached": len(ok), "of": len(r),
                              "corridors_mean": round(float(np.mean([x["corridors"] for x in ok])), 1) if ok else None,
                              "met_the_block": sum(x["blocked_met"] for x in r), "of_those_reached": sum(x["blocked_met"] and x["reached"] for x in r)}))  # fmt: skip
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", default="31001-31100")
    ap.add_argument(
        "--eyes",
        help="trained eyes.pt: real recorded pictures (--data) instead of made-up looks",
    )
    ap.add_argument("--data")
    ap.add_argument(
        "--tries",
        type=int,
        default=10,
        help="with pictures: starts and destinations per maze",
    )
    ap.add_argument("--alike", type=float, default=0.70)
    ap.add_argument("--goal-alike", type=float, default=0.75)
    ap.add_argument("--drift", type=float, default=0.08)
    a = ap.parse_args(argv)
    if a.eyes:
        return with_pictures(a)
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
