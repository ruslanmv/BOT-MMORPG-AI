"""The mathematics page: its numbers come from this program, and the proof by example really holds."""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "open_world"))
import solvable as s  # noqa: E402


def test_an_explorer_with_memory_always_arrives_when_nothing_is_final():
    rng = random.Random(5)
    worlds = [s.world(rng) for _ in range(25)]
    # holes seen beforehand, or a new start after each fall: both make every place reachable
    assert all(s.explore(w, rng, sees=1.0)[0] for w in worlds)
    assert all(s.explore(w, rng, again=10**6)[0] for w in worlds)
    # unseen holes without a new start: no memory helps
    assert sum(s.explore(w, rng)[0] for w in worlds) < 15


def test_the_shares_and_what_an_improvement_can_give():
    row = {"seed": 1, "way_m": 100}
    rows = [row | {"arrived": a, "fell_at_s": f} for a, f in ((True, None), (False, None), (False, 9), (False, 9))]  # fmt: skip
    q = s.shares(rows)
    assert q == {"fall": 0.5, "after_fall": 0.0, "no_fall": 0.5}
    assert s.arrive(q) == 0.25 and s.arrive(q, seen=1.0) == 0.5
    assert s.arrive(q, out=1.0) == 0.75


def test_the_chance_to_pass():
    assert abs(s.at_least(15, 20, 0.5) - 0.0207) < 1e-3
    assert abs(s.at_least(15, 20, s.needed(15, 20, 0.8)) - 0.8) < 1e-6


def test_the_failure_budget():
    row = {"way_m": 100, "fell_at_s": None}
    rows = [row | {"seed": i, "arrived": i < 5} for i in range(10)]
    b = s.budget(rows, target=0.5)
    assert b["share of today's failures to avoid"] == 0 and b["of it with a fall"] == 0
    assert s.budget(rows, target=0.8, steps=10)["each of the steps must succeed with"] == 0.978  # fmt: skip
