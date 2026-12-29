"""Explore engine plays: its sense of direction and of the middle of a corridor, and the final's mazes are refused."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_play as P  # noqa: E402


def test_right_is_a_quarter_turn_to_the_right_from_every_way():
    for way in range(4):
        assert (P.TURN[P.RIGHT[way]] - P.TURN[way]) % 360 == 90
        assert (P.TURN[P.BACK[way]] - P.TURN[way]) % 360 == 180


def test_distance_to_a_wall_tells_how_far_off_the_middle_it_is():
    assert P.off_middle(1.0) == P.off_middle(4.0) == P.off_middle(7.0) == 0
    assert P.off_middle(0.4) == pytest.approx(0.6)  # too close to that wall
    assert P.off_middle(4.5) == pytest.approx(-0.5)  # too far from it


@pytest.mark.parametrize("near,off,key", [(0.4, 0.6, "a"), (1.6, 0.6, "d")])
def test_it_steps_back_to_the_middle(near, off, key):
    p = P.Explorer.__new__(P.Explorer)
    held = []
    p.hold = lambda k, metres: held.append((k, round(metres, 1)))
    metres = [
        9.0,
        9.0,
        9.0,
        near,
    ]  # looking east, only the wall on its right (south) is near
    p.side_step(0, metres)
    assert held == [(key, off)]


def test_the_final_mazes_are_refused(tmp_path):
    pytest.importorskip("torch")
    source = Path(P.__file__).read_text(encoding="utf-8")
    assert "if seeds[-1] >= 37000" in source and "def referee(" in source
    player = source.split("class Explorer")[1].split("def referee(")[0]
    assert (
        '"where"' not in player and ".cell(" not in player and "maze." not in player
    )  # it never asks for positions
