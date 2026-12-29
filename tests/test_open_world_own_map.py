"""The own map of the marker walker (devtools/open_world/own_map.py) in a flat made-up world. No game."""

import math
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "open_world"))
import own_map as om  # noqa: E402


def play(wall, goal, eyes=False, seconds=120.0, seed=1, slip=0.0):
    """wall(x, z) -> bool. Returns (arrived, seconds, navigator, how far her own place is off)."""
    rnd, nav = random.Random(seed), om.Navigator()
    p, yaw, held, moving, t = (0.0, 0.0), 0.0, False, True, 0.0
    while t < seconds:
        d = math.dist(p, goal)
        if d <= 4:
            return True, t, nav, math.dist(p, nav.p)
        true = math.degrees(math.atan2(-(goal[0] - p[0]), goal[1] - p[1]))
        sees = abs(om.wrap(true - yaw)) < 45
        said = None
        if eyes:
            said = {
                s: any(wall(*om.ahead(p, yaw - s, f)) for f in (1.0, 2.0, 3.0))
                for s in (-45, 0, 45)
            }
        way, walk = nav.step(
            t, yaw, true + rnd.gauss(0, 1) if sees else None, moving, said, held
        )
        yaw += 5.5 if way is None else max(-20, min(20, om.wrap(way - yaw)))
        held, moving = walk, True
        if walk:
            q = om.ahead(p, yaw, om.SPEED * 0.1 * (1 - slip * rnd.random()))
            moving = not wall(*q)
            p = q if moving else p
        t += 0.1
    return False, t, nav, math.dist(p, nav.p)


def bar(x, z):  # a wall across the straight way, open at one end
    return 30 < z < 33 and -14 < x < 40


def pocket(x, z):  # open towards her: she must walk out again
    return (40 < z < 43 and -14 < x < 14) or (22 < z < 43 and 12 < abs(x) < 15)


def test_open_land_is_walked_straight():
    ok, t, nav, off = play(lambda x, z: False, (30, 90))
    assert ok and t < 1.15 * math.hypot(30, 90) / om.SPEED + 6 and off < 5


@pytest.mark.parametrize("wall", [bar, pocket])
@pytest.mark.parametrize("eyes", [False, True])
def test_it_gets_round_walls(wall, eyes):
    assert all(play(wall, (3, 85), eyes, seed=s)[0] for s in range(2))


def test_eyes_mean_fewer_bumps():
    bumps = [
        sum(len(play(pocket, (3, 85), e, seed=s)[2].hit) for s in range(2))
        for e in (False, True)
    ]
    assert bumps[1] < bumps[0]


def test_it_still_arrives_when_its_own_place_drifts():
    assert sum(play(bar, (3, 85), seed=s, slip=0.4)[0] for s in range(3)) == 3


def test_no_marker_no_walking():
    nav = om.Navigator()
    assert nav.step(0.0, 0.0, None, True) == (None, False)


def test_a_way_that_failed_here_is_not_tried_again():
    """It stood against the same wall for the rest of the run (2026-12-29): the aim cut the corner of its own plan."""
    nav = play(pocket, (3, 85), seed=0)[2]
    worst = max(
        sum(math.dist(p, q) < 0.5 and abs(om.wrap(v - w)) < 20 for q, v in nav.tried)
        for p, w in nav.tried
    )
    assert worst <= 3
