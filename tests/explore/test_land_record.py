"""Open landscape: what counts as walkable, and that practice and final worlds are never recorded."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
from land_record import FAR, PITCH, ahead, grid, main, walkable  # noqa: E402


def test_walkable_stops_at_steps_water_and_drops():
    h = np.full((40, 40), 5)
    assert walkable(h, 10, 10, 0) == FAR
    h[10, 14] = 6  # one block up is fine
    assert walkable(h, 10, 10, 0) == FAR
    h[10, 14] = 7  # two are not
    assert walkable(h, 10, 10, 0) == 3
    h[10, 14] = -1  # water or a tree
    assert walkable(h, 10, 10, 0) == 3
    h[10, 14] = 1  # too deep to come back
    assert walkable(h, 10, 10, 0) == 3


def test_the_label_is_measured_from_where_the_player_stands_and_looks():
    from maze_world import YAW

    h = np.full((40, 40), 5)
    for way in range(4):
        assert ahead(h, 20, 20, YAW[way]) == FAR
    h[10, 14:] = 9  # a wall in this one row only
    assert walkable(h, 10, 10, 0) == 3
    assert 3 <= ahead(h, 10, 10, YAW[0]) < 4  # straight at it
    assert ahead(h, 10, 11, YAW[0]) == FAR  # a step to the side: free
    h[:, 14:] = 9
    for way in (1, 2, 3):
        assert ahead(h, 10, 10, YAW[way]) >= PITCH  # the other ways stay open


def test_the_grid_stays_on_this_side_of_the_river():
    h = np.full((60, 60), 5)
    h[:, 30] = -1
    g = grid(h, (12, 30), most=200)
    assert len(g) > 10 and all(x < 30 for x, _ in g)
    assert all((x - 12) % PITCH == 0 and (z - 30) % PITCH == 0 for x, z in g)


def test_practice_and_final_worlds_are_refused():
    for seeds in ("43001", "42009-43001", "47001-47002"):
        with pytest.raises(SystemExit):
            main(["--seeds", seeds, "--out", "/nonexistent"])
