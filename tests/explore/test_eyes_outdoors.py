"""More varied training pictures keep both visits a pair, and the limit check counts the nearest places."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_eyes as M  # noqa: E402


def test_vary_keeps_shape_and_mirrors_both_visits_alike():
    pics = np.zeros((4, 90, 160, 3), np.uint8)
    pics[:, :, :60] = 200  # bright on the left
    sides = set()
    for seed in range(12):
        v = M.vary(pics, np.random.default_rng(seed))
        assert v.shape == pics.shape and v.dtype == np.uint8
        left = [bool(p[:, :30].mean() > p[:, -30:].mean()) for p in v]
        assert len(set(left)) == 1
        sides.add(left[0])
    assert sides == {True, False}


def test_neighbours_are_the_nearest_places_only():
    n = 5
    d = {
        "pics": np.random.default_rng(0).integers(
            0, 255, (n * 8, 90, 160, 3), np.uint8
        ),
        "cell": np.repeat([[6 * i, 0] for i in range(n)], 8, axis=0),
        "takes": 2,
    }
    near, same = M.neighbours(M.Eyes(), [d])
    assert len(near) == 2 * (n - 1) and len(same) == n


def test_fine_and_coarse_eyes_are_told_apart_when_loaded(tmp_path):
    import torch

    x = torch.zeros(2, 3, 90, 160)
    for fine in (False, True):
        net = M.Eyes(fine=fine).eval()
        torch.save(net.state_dict(), tmp_path / "eyes.pt")
        again = M.saved(tmp_path / "eyes.pt")
        assert torch.allclose(net(x)[0], again(x)[0])
