"""The explorer's way out of rocks: towards the nearest road on the minimap, never back towards the rock."""

import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path[:0] = [
    str(Path(__file__).resolve().parents[1] / "devtools" / d)
    for d in ("outdoor_map", "pc_control")
]
import explore_live as e  # noqa: E402


def _crop():
    """Olive land, a beige road 30 pixels east of the player, water 40 pixels to the west."""
    im = np.full((192, 192, 3), (40, 110, 100), np.uint8)  # BGR olive
    cv2.line(im, (126, 20), (126, 170), (150, 185, 200), 6)  # beige road
    cv2.rectangle(im, (20, 40), (56, 150), (170, 120, 40), -1)  # blue water
    return im


def test_the_nearest_road_is_found_and_the_rock_way_is_avoided():
    assert abs(e.road_way(_crop()) - 90) <= 10
    other = e.road_way(_crop(), avoid=[90])
    assert other is not None and abs((other - 90 + 180) % 360 - 180) > 40


def test_no_road_in_sight():
    assert e.road_way(np.full((192, 192, 3), (40, 110, 100), np.uint8)) is None


def test_road_and_water_colours():
    road, water = e.colours(_crop())
    assert road[96, 126] and water[96, 38] and not road[96, 96] and not water[96, 96]
