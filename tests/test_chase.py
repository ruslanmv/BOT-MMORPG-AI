"""The pretend hour with enemies: the same seed gives the same hour, and the rules do what they say."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "chase"))
import chase  # noqa: E402


def test_same_seed_same_hour():
    a, b = (chase.Hour(3, {}, True).play(0.1) for _ in range(2))
    assert a == b


def test_nobody_is_hit_during_the_loading_screen():
    w = chase.Hour(4, {}, True)
    w.foes[0].update(on=True, pos=list(w.pos), home=tuple(w.pos))
    w.go(20.0, safe=True)
    assert w.hp == 1.0
    w.foes[0].update(on=True, pos=list(w.pos))
    w.go(20.0)
    assert w.hp < 1.0 or w.fallen


def test_low_health_ends_the_running_and_the_statue_makes_all_well():
    w = chase.Hour(5, {"low": 0.5, "statue": 0.7})
    w.hp = 0.4
    assert not w.escape()
    w.hit()
    assert w.hp == 1.0 and w.count["statues"] == 1


def test_a_bar_in_sight_turns_her_away():
    w = chase.Hour(6, {"berth": 1})
    w.way = w.cam = 0.0
    x, y = w.pos
    w.bad = [(x, y - 10, 1e9)]
    w.choose()
    assert chase.leave.apart(w.way, 0.0) >= 45


def test_berth_keeps_away_forgets_and_never_leaves_her_without_a_way():
    from berth import Berth

    b, here, all_ways = Berth(), (0.0, 0.0), list(range(0, 360, 45))
    assert b.keep(0, here, all_ways) == all_ways
    assert b.look(0, here, [0.0]) and not b.look(0, here, [])
    left = b.keep(1, here, all_ways)
    assert 0 not in left and 45 not in left and 315 not in left and 180 in left
    assert b.keep(1, here, [0]) == [0]
    assert b.keep(61, here, all_ways) == all_ways
    b.look(70, here, [0.0])
    b.fresh()
    assert b.keep(71, here, all_ways) == all_ways
    two = Berth(looks=2)
    assert not two.look(0, here, [0.0]) and two.look(0.4, here, [0.0])
