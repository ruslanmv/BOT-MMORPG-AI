"""Edges of drops: the labels from the height of the ground (no game)."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "edge_eyes"))
import luanti_edges as e  # noqa: E402

NORTH, EAST = 0.0, -math.pi / 2  # yaw 0 looks to +z, the yaw grows to the left


def land(rule):
    return np.array([[rule(x, z) for x in range(40)] for z in range(40)], float)


def test_a_cliff_is_an_edge_and_only_that_way():
    h = land(lambda x, z: 20 if z < 24 else 5)
    kind, far = e.edge(h, 20, 20, NORTH)
    assert (kind, far) == (
        "edge",
        3.5,
    )  # the border of the last block; it was 2.5 or 3.0 before 2026-12-28
    assert e.edge(h, 20, 20, NORTH + math.pi)[0] == "open"
    assert e.edge(h, 20, 20, EAST)[0] == "open"


@pytest.mark.parametrize("at", range(6, 14))
@pytest.mark.parametrize("gap", range(1, 9))
def test_the_brink_is_where_it_is_from_every_place(at, gap):
    h = land(lambda x, z: 20 if z < at + gap else 5)
    assert e.edge(h, 20, at, NORTH) == ("edge", gap - 0.5)
    assert e.edge(h[::-1], 20, 39 - at, NORTH + math.pi) == ("edge", pytest.approx(gap - 0.5, abs=0.26))  # fmt: skip
    assert e.edge(h.T, at, 20, EAST) == ("edge", pytest.approx(gap - 0.5, abs=0.26))
    slant, far = e.edge(h, 20, at, NORTH + math.pi / 4)
    true = (gap - 0.5) * math.sqrt(2)
    assert (slant == "edge" and true <= far + 0.01 < true + 0.27) or true > e.FAR - 0.25


def test_a_slope_a_low_step_and_a_far_cliff_are_no_edges():
    assert e.edge(land(lambda x, z: 40 - z), 20, 20, NORTH)[0] == "open"
    assert e.edge(land(lambda x, z: 20 if z < 24 else 17), 20, 20, NORTH)[0] == "open"
    assert e.edge(land(lambda x, z: 20 if z < 34 else 5), 20, 20, NORTH)[0] == "open"


def test_two_high_steps_together_are_a_fall():
    h = land(lambda x, z: 20 if z < 23 else 17 if z < 24 else 14)
    assert e.edge(h, 20, 20, NORTH)[0] == "edge"


def test_a_wall_before_the_cliff_keeps_her_safe():
    h = land(lambda x, z: 20 if z < 22 else 24 if z < 24 else 2)
    assert e.edge(h, 20, 20, NORTH)[0] == "wall"


def test_left_and_right_are_not_mixed_up():
    h = land(
        lambda x, z: 20 if x < 23 else 5
    )  # the cliff is in the east, on the right of north
    left, _, right = (e.edge(h, 20, 20, NORTH - math.radians(w)) for w in e.WAYS)
    assert right[0] == "edge" and left[0] == "open"


def test_the_numbers_count_what_the_rule_says():
    n = pytest.importorskip("edge_net")
    y, far = np.array([[1, 1, 0], [0, -1, 0]]), np.array([[2.0, 5, 0], [0, 8, 0]])
    p = np.array([[0.9, 0.2, 0.1], [0.6, 0.99, 0.3]])
    r = n.numbers(p, y, far, 0.5)
    assert (r["edges"], r["found"], r["close_edges"], r["close_found"]) == (2, 0.5, 1, 1.0)  # fmt: skip
    assert r["no_edge"] == 3 and r["false_alarms"] == 0.333


def test_room_for_the_camera_behind_her():
    high = np.zeros((40, 40))
    assert e.room(high, 20, 20, 0.0, 0.4)
    high[17, 20] = 6.0  # yaw 0 looks to +z: this wall is behind her
    assert not e.room(high, 20, 20, 0.0, 0.4)
    assert e.room(high, 20, 20, np.pi, 0.4)  # and now in front of her
    high[17, 20] = np.nan
    assert not e.room(high, 20, 20, 0.0, 0.4)
