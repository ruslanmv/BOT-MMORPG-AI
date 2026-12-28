"""Leaving a dead end: nothing behind a known wall is a goal, and several walls with nothing new mean going back."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "outdoor_map"))
import dead_ends as de  # noqa: E402
import detect  # noqa: E402
import memory  # noqa: E402


def test_ground_behind_a_wall_is_no_goal():
    walls = detect.Blocked()
    walls.add((0, 0), 90)  # walking east from here is a wall
    assert de.behind(walls, (30, 5)) and de.crosses(walls, (-20, 0), (40, 0))
    assert not de.behind(walls, (-30, 0)) and not de.behind(walls, (0, 40))
    assert not de.behind(walls, (200, 0))  # far beyond: nobody knows
    assert not de.crosses(walls, (-20, 0), (-20, 60))
    assert not de.crosses(walls, (20, 0), (-20, 0))  # back over it from the other side


def test_unknown_squares_behind_walls_count_nothing():
    cov, walls = memory.Coverage(), detect.Blocked()
    cov.walk(np.array([0.0, 0]), np.array([1.0, 0]))
    before = de.worth(cov, walls)((0, 0))
    assert before == memory.edge_score(cov)((0, 0))
    walls.add((0, 0), 0)
    assert 0 < de.worth(cov, walls)((0, 0)) < before


def test_a_dead_end_needs_walls_close_together_and_nothing_new():
    d = de.DeadEnd()
    for t in (0, 10, 20):
        assert not d.here(t, (0, 0), [])
        d.wall(t, (t / 4, 0))
    assert not d.here(21, (0, 0), [15, 16, 17, 18])  # still finding new ground
    assert not d.here(21, (100, 0), [])  # the walls are far away
    assert d.here(21, (0, 0), [15]) and d.found == 1
    assert not d.here(22, (0, 0), [])  # said once
    for t in (0, 50, 100):  # walls now and then are no dead end
        d.wall(t, (0, 0))
    assert not d.here(101, (0, 0), [])


def test_the_nearest_place_with_something_untried_wins():
    trail = [np.array([float(x), 0]) for x in range(0, 121, 6)]
    score = lambda p: 20 if p[0] < 5 else 15 if 75 < p[0] < 85 else 1  # noqa: E731
    t = memory.Trails(trail)
    assert t.route((120, 0), score)[-1][0] < 5
    assert 75 < t.route((120, 0), score, per_px=0.15)[-1][0] < 85
