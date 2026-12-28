import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(HERE / "walking_eyes"), str(HERE / "outdoor_map")]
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


def test_a_saved_corner_scores_like_the_whole_picture():
    import check
    import cv2
    import numpy as np

    full = cv2.GaussianBlur(np.random.default_rng(3).integers(0, 255, (1080, 1920, 3), np.uint8), (0, 0), 6)  # fmt: skip
    full = cv2.normalize(full, None, 0, 255, cv2.NORM_MINMAX)
    again = check.whole(full[int(1080 * 0.85) :, int(1920 * 0.85) :])
    assert again.shape == full.shape
    hud = check.ex.Hud(check.ex.Hud.corner(full))
    assert abs(hud.score(again) - hud.score(full)) < 0.01
