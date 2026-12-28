"""What is around her, and the short way through it."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "local_map"))
from local_map import LocalMap  # noqa: E402


def off(a, b):
    return abs((a - b + 180) % 360 - 180)


def test_straight_on_when_nothing_is_known():
    assert off(LocalMap().way((0, 0), (0, -50), [], [], []), 0) <= 15


def test_round_a_wall_she_met():
    m, walls = LocalMap(), [((0.0, 0.0), 0.0), ((-6.0, 0.0), 0.0), ((6.0, 0.0), 0.0)]
    pos, path = np.array([0.0, 0.0]), []
    for _ in range(40):  # walks what it is told, 2 pixels a time
        w = m.way(pos, (0, -40), [*path], walls, [], now_way=None)
        pos = pos + 2 * np.array([np.sin(np.radians(w)), -np.cos(np.radians(w))])
        path.append(pos.copy())
        assert m.cell(pos) not in m.closed
        if np.hypot(*(pos - (0, -40))) < 5:
            break
    assert np.hypot(*(pos - (0, -40))) < 5


def test_a_warning_turns_her_and_the_newest_answer_counts():
    m = LocalMap()
    seen = [((0.0, 0.0), 0.0, True)] * 2
    assert off(m.way((0, 0), (0, -50), [], [], seen), 0) >= 20
    seen = seen + [((0.0, 0.0), 0.0, False)] * 3
    assert off(m.way((0, 0), (0, -50), [], [], seen), 0) <= 15


def test_walked_ground_is_open_whatever_the_eyes_say():
    m = LocalMap()
    trail = [(0.0, -2.0 * k) for k in range(20)]
    assert (
        off(m.way((0, 0), (0, -38), trail, [], [((0.0, 0.0), 0.0, True)] * 5), 0) <= 15
    )


def test_never_into_water_and_none_when_shut_in():
    assert (
        LocalMap().way((0, 0), (0, -50), [], [], [], water=lambda c: c != (0, 0))
        is None
    )
    w = LocalMap().way(
        (0, 0), (0, -50), [], [], [], water=lambda c: c[1] < -1 and abs(c[0]) < 6
    )
    assert w is not None and off(w, 0) >= 30


def test_no_swinging():
    m = LocalMap()
    assert m.way((0, 0), (0, -50), [], [], [], now_way=20) == 20
    assert m.way((0, 0), (0, -50), [], [((0.0, 0.0), 20.0)], [], now_way=20) != 20


def test_begins_again_with_the_explorers_map():
    m = LocalMap()
    m.way((0, 0), (0, -50), [(0, 0)] * 5, [((0.0, 0.0), 0.0)], [])
    m.way((0, 0), (0, -50), [(0, 0)], [], [])
    assert not m.closed


def test_first_step_never_cuts_a_corner_of_water():
    wet = {(0, -1), (1, 0)}
    rg = np.random.default_rng(1)
    for case in range(200):
        pos = (0.1, 1.5) if not case else rg.uniform(0, 3, 2)
        target = (30, -30) if not case else rg.uniform(-40, 40, 2)
        m = LocalMap()
        w = m.way(pos, target, [], [], [], water=wet.__contains__)
        assert w is None or not (m._ray(pos, w, 0.5, 4.0) & wet), (pos, target, w)
