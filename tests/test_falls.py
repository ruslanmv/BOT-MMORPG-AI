"""The fall finder: what counts as a fall, how finds are counted (no game)."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "falls"))
import falls as f  # noqa: E402

T = np.arange(40) * 0.1


def path(*parts):
    """Heights from (pictures, metres a second) pieces."""
    v = np.concatenate([np.full(n, s, float) for n, s in parts])
    return 50 + np.cumsum(np.r_[0, v[:39]] * 0.1)


def test_a_real_fall_counts_and_stairs_do_not():
    fall = 50 - np.where(
        T > 1, 4.9 * (np.minimum(T, 2.3) - 1) ** 2, 0
    )  # 8 metres, free
    y = f.truth(T, fall)
    assert len(f.spans(y == 1)) == 1
    a, b = f.spans(y == 1)[0]
    assert 11 <= a <= 13 and 22 <= b <= 24
    assert (f.truth(T, path((40, -4.2))) != 1).all()  # a long slope, 16 metres down
    stairs = 50 - np.repeat(np.arange(10), 4)
    assert (f.truth(T, stairs) != 1).all()
    assert (f.truth(T, path((10, 0), (3, 6), (4, -6), (23, 0))) == 0).all()  # a jump


def test_a_small_drop_counts_as_neither():
    y = f.truth(T, 50 - np.where(T > 1, 4.9 * (np.minimum(T, 1.9) - 1) ** 2, 0))
    assert set(y) == {0, -1}


def test_finds_are_counted_once_and_single_pictures_are_nothing():
    p = np.zeros(40)
    p[[5, 12, 13, 14, 17, 18, 30, 31]] = 0.9
    assert f.finds(p, 0.5) == [(12, 18), (30, 31)]
    y = np.zeros(40, int)
    y[12:19] = 1
    r = f.score([(None, y, T, 0)], [p], 0.5)
    assert (r["falls"], r["found"], r["false"]) == (1, 1.0, 1)


def test_ground_that_rushes_up_is_up():
    land = np.random.default_rng(1).integers(0, 255, (200, 160), np.uint8)
    land = np.repeat(np.repeat(land[::4, ::4], 4, 0), 4, 1)
    pics = [
        land[2 * i : 2 * i + 90] for i in range(4)
    ]  # the picture's content moves up by 2
    move = f.movement(pics, np.arange(4) * 0.1)
    assert np.median(move[2, : f.TILES]) == pytest.approx(2 / 90 / 0.1, abs=0.08)
    assert abs(np.median(move[2, f.TILES : -1])) < 0.05
