"""No game or official test worlds. The referee alone sees height and position."""

import math
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "open_world"))
import own_map as om  # noqa: E402
import pit_practice as trial  # noqa: E402


@pytest.mark.parametrize("index", [0, 6, 9])
def test_escape_in_both_directions_and_ahead(index):
    rng = random.Random(41)
    for _ in range(index + 1):
        land = trial.Land(rng)
    assert land.height((0, land.start - 0.1)) - land.height((0, land.start)) > 3
    assert land.wet(land.lake[:2])
    ok, falls, nav, _ = trial.play(land, 4100 + index)
    assert ok and falls == 1
    assert nav.pits
    q = next(iter(nav.pits))
    price = nav.cost(q, 120)
    nav.pits.clear()
    assert nav.cost(q, 120) < price


def test_recovery_requires_nearby_recent_impacts():
    n = om.Navigator()
    for i in range(10):
        n.step(i, 0, 0, True, {0: True}, held=False)
    assert not n.pits
    for t, x in [(10, 0), (36, 0), (37, 25), (38, 0)]:
        n.p = (x, 0)
        assert n._escape(t, 0, True, 0, None) is None
    assert n._escape(39, 0, True, 0, None) == (100, False)
    assert n._escape(40, 100, False, 0, None) == (100, True)


@pytest.mark.parametrize("stop", ["water", "closed", "budget", "exit"])
def test_wall_search_yields_to_planner(stop):
    n = om.Navigator()
    n.rim = om.RimSearch(0, 0, 1, n.p)
    if stop == "water":
        n.wet.add(om.cell(om.ahead(n.p, 100, 2)))
    if stop == "exit":
        n.rim.probing = True
        n.rim.distance = 10
    assert (
        n._escape(90 if stop == "budget" else 1, 100, False, 0, {0: stop == "closed"})
        is None
    )
    assert n.rim is None and n.planned is None


def test_tangent_follows_rotated_wall():
    r = om.RimSearch(0, 30, 1, (0, 0))
    r.advance(False, 0.9, (0, 0))
    assert r.probing
    r.advance(True, 0, om.ahead((0, 0), 110, 3))
    assert math.isclose(r.heading(), 120)
    assert not r.probing
