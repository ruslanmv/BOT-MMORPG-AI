import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(HERE / "walking_eyes"), str(HERE / "outdoor_map")]
import icon_check as check  # noqa: E402
import made_up  # noqa: E402
from icons import Icons  # noqa: E402


def land(r, low=20, high=150):
    import cv2

    x = r.integers(low, high, (54, 96, 3), np.uint8)
    return cv2.resize(x, (1920, 1080), interpolation=cv2.INTER_CUBIC)


def learned(r):
    eyes = Icons()
    for _ in range(6):
        im = land(r)
        made_up.icons(im, r)
        eyes.learn(im)
    return eyes


def test_the_icons_are_seen_over_other_land_and_missed_when_gone():
    r = np.random.default_rng(1)
    eyes = learned(r)
    for _ in range(5):
        bare = land(r)
        with_icons = bare.copy()
        made_up.icons(with_icons, r)
        assert eyes.score(with_icons) > 0.6
        assert eyes.score(bare) < 0.2


def test_nothing_learned_says_nothing_and_white_everywhere_is_no_icon():
    eyes = Icons()
    assert eyes.score(np.zeros((1080, 1920, 3), np.uint8)) is None
    eyes = learned(np.random.default_rng(2))
    assert eyes.score(np.full((1080, 1920, 3), 250, np.uint8)) == 0.0
    assert eyes.score(np.zeros((1080, 1920, 3), np.uint8)) == 0.0


def test_a_saved_corner_scores_like_the_whole_picture(tmp_path):
    import cv2

    r = np.random.default_rng(3)
    eyes, im = learned(r), land(r)
    made_up.icons(im, r)
    cv2.imwrite(str(tmp_path / "not_walking_0007_corner.png"), im[int(1080 * 0.85) :, int(1920 * 0.85) :])  # fmt: skip
    ((_, back),) = check.pictures(tmp_path)
    assert back.shape == (1080, 1920, 3)
    assert abs(eyes.score(back) - eyes.score(im)) < 0.02
