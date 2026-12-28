import sys
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import bigmap  # noqa: E402


def _map():
    im = np.zeros((720, 1280, 3), np.uint8)
    im[:] = (50, 106, 79)  # grass (BGR)
    im[350:360, 640:1000] = (121, 169, 173)  # a road going east
    im[100:350, 300:500] = (158, 148, 56)  # water to the north-west
    im[352:362, 632:644] = (255, 214, 0)  # her cyan arrow
    return im


def test_her_arrow_the_road_and_a_way_along_it():
    g = bigmap.read(_map())
    assert g.player is not None and abs(g.player[0] - 637.5) < 3
    got = bigmap.goal(g)
    assert got and abs(got["way"] - 90) < 10 and got["road"]


def test_ways_already_taken_are_avoided_and_water_is_not_crossed():
    im = _map()
    im[100:360, 630:640] = (121, 169, 173)  # a second road going north
    g = bigmap.read(im)
    way = bigmap.goal(g, visited_ways=[90.0])["way"]
    assert min(way, 360 - way) < 15  # north
    assert bigmap.compass(0, -1) == 0 and bigmap.compass(1, 0) == 90
