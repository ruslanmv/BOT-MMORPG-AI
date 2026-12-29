import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "survival"))
import red_arrows as ra  # noqa: E402


def _frame(points):
    im = np.full((1080, 1920, 3), (150, 120, 60), np.uint8)  # blue-grey rock
    for x, y in points:
        cv2.circle(
            im, (x, y), 9, (99, 87, 255), -1
        )  # the arrows' measured pinkish red (B 99 > 90: the old rule missed it)
    return im


def test_pinkish_red_arrow_behind_left_gives_a_left_turn_of_about_145_degrees():
    t = ra.arrows(_frame([(761, 908)]))
    assert len(t) == 1 and -156 < t[0] < -146


def test_hud_marks_are_ignored_and_the_smallest_turn_wins():
    im = _frame(
        [(86, 26), (1700, 290), (1310, 330)]
    )  # top icon badge, team list, enemy ahead-right (the ring as measured on 540 pictures)
    t = ra.arrows(im)
    assert len(t) == 1 and 0 < ra.nearest(t) < 90


def test_two_parts_of_one_arrow_count_once():
    assert len(ra.arrows(_frame([(761, 908), (764, 898)]))) == 1
