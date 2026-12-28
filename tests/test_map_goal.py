"""A goal for exploring, read from the big map with what her own steps taught her."""

import sys
from pathlib import Path

import pytest

np, cv2 = pytest.importorskip("numpy"), pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "map_goal"))
import map_goal as mg  # noqa: E402

GREEN, BROWN = (90, 160, 90), (60, 80, 120)


def land():
    """Green to walk on, a brown wall with one gap low down, green behind it."""
    pic = np.full((480, 640, 3), GREEN, np.uint8)
    pic[:380, 300:340] = BROWN
    return pic


WALKED = [(x, y) for x in range(40, 280, 8) for y in (60, 100, 140)]
WALLS = [(304, y) for y in range(40, 200, 8)]


def taught():
    m = mg.MapGoal(land())
    m.teach(WALKED, WALLS)
    return m


def test_too_little_known_is_said():
    g = mg.MapGoal(land()).goal((100, 100))
    assert not g["ok"] and "too few" in g["why"]


def test_the_way_goes_round_the_mountain_never_through():
    g = taught().goal((260, 100))
    assert g["ok"] and g["new"] > 0 and g["sure"] >= mg.SURE
    assert not any(296 <= x < 344 and y < 376 for x, y in g["way"])


def test_brown_far_away_is_known_as_mountain():
    p = taught().read()
    assert p[300 // 8, 320 // 8] < 0.5 < p[300 // 8, 150 // 8]


def test_a_colour_never_seen_is_no_way():
    pic = land()
    pic[200:, :] = (200, 40, 200)
    m = mg.MapGoal(pic)
    m.teach(WALKED, WALLS)
    g = m.goal((100, 100))
    assert not g["ok"] or all(y < 208 for _, y in g["way"])


def test_a_failure_changes_the_way():
    m = taught()
    g = m.goal((260, 100))
    x = g["way"][len(g["way"]) // 2]
    m.failed(x)
    h = m.goal((260, 100))
    assert x not in h.get("way", [])


def test_a_failure_on_ground_she_has_walked_counts_too():
    m = taught()
    m.teach([(x, 300) for x in range(200, 330, 8)])
    m.failed((280, 300))
    assert m.read()[300 // 8, 280 // 8] < 0.1


def test_outside_the_picture():
    assert "outside" in taught().goal((-50, 9))["why"]


def test_from_her_saved_map():
    state = {
        "visited": [(x / 2, y / 2) for x, y in WALKED],
        "walls": [[[(x - 16) / 2, y / 2], 90] for x, y in WALLS],
    }
    m = mg.from_saved(land(), state, lambda p: (2 * p[0], 2 * p[1]))
    assert m.walked.sum() > 40 and m.blocked[:, 37:39].any()
    assert m.goal((260, 100))["ok"]
