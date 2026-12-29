"""Rocks on the small map: a thin dark line ahead is seen, nothing is seen the other way."""

import sys
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "floor_eyes"))


def test_a_dark_line_ahead_is_a_rock_and_only_there():
    import map_lines

    land = np.full((192, 192, 3), (60, 130, 130), np.uint8)
    cv2.line(land, (110, 60), (110, 130), (25, 60, 60), 2)
    line = map_lines.lines(land)
    assert map_lines.ahead(line, 90) > 0.5
    assert map_lines.ahead(line, 270) < 0.05
    # an older picture, she has walked 10 pixels towards the line since
    assert map_lines.ahead(line, 90, 0, 7, at=(10, 0)) > 0.5
