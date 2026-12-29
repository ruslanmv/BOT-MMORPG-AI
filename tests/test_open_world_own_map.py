"""The own map of the marker walker (devtools/open_world/own_map.py) in a flat made-up world. No game."""

import math
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "open_world"))
import own_map as om  # noqa: E402


def play(wall, goal, eyes=False, seconds=120.0, seed=1, slip=0.0, metres=False):
    """wall(x, z) -> bool. Returns (arrived, seconds, navigator, how far her own place is off)."""
    rnd, nav = random.Random(seed), om.Navigator(late=0.8 if metres else 0.0)
    p, yaw, held, moving, t = (0.0, 0.0), 0.0, False, True, 0.0
    was = []

    def steady(yaw, held, moving):
        """As the round map says it: only after 0.8 seconds with the same view."""
        if not held or (was and was[-1][0] != yaw):
            was.clear()
        was.append((yaw, moving))
        if len(was) < 9:
            return None
        on = sum(m for _, m in was[-8:]) >= 2
        if not on:
            was.clear()
        return on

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
            t,
            yaw,
            true + rnd.gauss(0, 0.4 if metres else 1) if sees else None,
            steady(yaw, held, moving) if metres else moving,
            said,
            held,
            round(d) if metres and sees and rnd.random() < 0.5 else None,
        )
        turn = 5.5 if way is None else max(-20, min(20, om.wrap(way - yaw)))
        yaw += 0 if metres and walk and abs(turn) < 4 else turn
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


def test_steps_against_a_wall_are_taken_back():
    nav = om.Navigator(late=0.8)
    for i in range(31):
        nav.step(i / 10, 0.0, 0.0, True if i < 24 else None, held=i > 0)
    assert nav.p[1] == pytest.approx(12.0, abs=0.1)
    nav.step(3.1, 0.0, 0.0, False)
    assert nav.p[1] == pytest.approx(9.0, abs=0.5) and nav.hit and nav.tried
    assert all(z * om.CELL <= nav.p[1] + om.CELL for _, z in nav.walked)


def test_standing_is_read_from_the_round_map():
    np = pytest.importorskip("numpy")
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "devtools" / "luanti_wood")
    )
    walk = pytest.importorskip("walk")
    land = np.random.default_rng(0).integers(0, 255, (400, 640, 1), np.uint8)
    for speed, want in ((0, False), (2, True)):
        st, said = walk.Standing((640, 360)), []
        for i in range(12):
            pic = np.repeat(land[i * speed :][:360], 3, axis=2)
            said.append(st.moving(i / 10, pic, 0.0, True))
        assert said[0] is None and want in said and (not want) not in said
    st = walk.Standing((640, 360))
    assert {st.moving(i / 10, pic, i * 9.0, True) for i in range(12)} == {None}


@pytest.mark.parametrize("wall", [bar, pocket])
def test_metres_and_the_round_map_are_enough(wall):
    """As in the game: she is slower than she thinks, and only a steady view says whether she gets on."""
    got = [
        play(wall, (3, 85), seconds=240, seed=s, slip=0.4, metres=True)
        for s in range(2)
    ]
    assert all(g[0] for g in got) and max(g[3] for g in got) < 5


def test_she_looks_for_a_marker_she_lost():
    nav = om.Navigator()
    nav.step(0.0, 0.0, 0.0, True, metres=60)
    said = [nav.step(i / 10, 0.0, None, True, held=False) for i in range(1, 200)]
    assert said[90][1] and not said[125][1]  # walks on first, then stops to look
    assert None in [w for w, _ in said[140:]] and said[-1][0] is not None


def test_she_walks_round_a_lake_the_round_map_shows():
    np = pytest.importorskip("numpy")
    nav = om.Navigator()
    nav.step(0.0, 0.0, 0.0, True, metres=60)
    side, up = (v.ravel() for v in np.meshgrid(np.arange(-50, 51), np.arange(-50, 51)))
    lake = (abs(side - 5) < 20) & (up > 15) & (up < 35)
    nav.ground(0.0, side, up, lake)
    path = nav.plan(1.0)
    assert path[-1] == om.cell(nav.goal()) and not set(path) & nav.wet
    assert (
        min(q[0] for q in path) * om.CELL <= -15
    )  # the short way round is on the left
    nav.ground(90.0, side, up, lake)  # turned left: the same lake is now to her left
    assert (-12, 2) in nav.wet and om.cell((5, 25)) not in nav.wet
    nav.ground(0.0, side, up, lake & False)
    assert not nav.wet and not nav.shore


def test_a_ray_from_a_tipped_view():
    pytest.importorskip("numpy")
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "devtools" / "luanti_wood")
    )
    walk = pytest.importorskip("walk")
    assert walk.ray(320, 180, (640, 360), 248.0, 45.0) == pytest.approx((0, -45))
    right, up = walk.ray(568, 180, (640, 360), 248.0, 0.0)
    assert right == pytest.approx(45) and up == pytest.approx(0)
    # looking 60 degrees down, something at the side is further round than in a level view
    assert walk.ray(568, 180, (640, 360), 248.0, 60.0)[0] == pytest.approx(
        63.4, abs=0.1
    )


def test_with_good_eyes_she_does_not_walk_into_a_hole():
    """2026-12-29: her map said closed and she walked on, through the corner or while still turning."""
    import eyes_practice as ep

    land = ep.Land(random.Random(0))
    land.goal, land.wall = (0, 60), []
    land.hole = [(-6, 12, 25, 32), (-20, -8, 38, 44)]
    found, alarm, ep.FOUND, ep.ALARM = ep.FOUND, ep.ALARM, 1.0, 0.0
    try:
        got = [ep.play(land, s, 40.0, careful=1.0) for s in range(6)]
    finally:
        ep.FOUND, ep.ALARM = found, alarm
    assert "fell" not in got and got.count("arrived") >= 5


def test_the_looks_are_added_up_and_a_doubtful_direction_is_left():
    nav = om.Navigator(weigh=40.0, careful=1.0)
    nav.t, nav.way = 0.0, 0.0
    nav.looks.append((0.0, (0.0, 0.0), 0.0, 2.0))
    nav.looks.append((0.0, (0.0, 0.0), 45.0, -2.0))
    nav.aside(0.0)
    assert 20 < abs(nav.way) <= 45
    # all round closed: the map decides, she does not stand there for ever
    nav.way = 0.0
    nav.looks.extend((0.0, (0.0, 0.0), w, 2.0) for w in range(-180, 180, 15))
    nav.aside(0.0)
    assert nav.way == 0.0
