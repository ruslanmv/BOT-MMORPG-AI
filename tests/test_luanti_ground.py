"""Lessons with exact answers from the practice world: which answers count, and a fair mix of places."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_obstacles")
)
import luanti_ground as lg  # noqa: E402


def test_only_near_things_get_an_answer():
    assert lg.label("open", 6) == "open"
    assert lg.label("wall", 3.5) == "wall" and lg.label("wall", 5) is None
    assert lg.label("edge", 4.5) == "edge" and lg.label("edge", 5) is None
    assert lg.label("wet", 1) is None and lg.label("none", 1) is None


def test_edges_walls_and_open_places_come_equally_often():
    o = ["open", 6]
    ways = [[["edge", 2], o, o]] * 20 + [[["wall", 2], o, o]] * 200 + [[o, o, o]] * 300
    got = lg.choose(ways, np.random.default_rng(0), 30)
    assert len(set(got)) == 30
    assert [sum(a <= i < b for i in got) for a, b in ((0, 20), (20, 220), (220, 520))] == [10, 10, 10]  # fmt: skip
    assert all(i < 520 for i in lg.choose(ways[:5], np.random.default_rng(0), 30))
