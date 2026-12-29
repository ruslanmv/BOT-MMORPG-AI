"""The driving network's labels, its honest score, and that it can learn at all. Without a game."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

FILE = Path(__file__).resolve().parents[1] / "devtools/drive/drive_net.py"
spec = importlib.util.spec_from_file_location("drive_net", FILE)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def test_a_picture_is_paired_with_what_the_player_did_next():
    pad_t = np.arange(0, 3, 0.004)
    pad = np.stack(
        [
            np.where(pad_t >= 1, -1.0, 0.0),
            np.full(len(pad_t), 0.5),
            np.zeros(len(pad_t)),
        ],
        1,
    )
    y = d.labels([0.5, 0.9, 1.0, 2.99], pad_t, pad, ("left_x", "gas", "brake"))
    assert y[0, 0] == 0 and -0.6 < y[1, 0] < -0.4 and y[2, 0] == y[3, 0] == -1
    assert np.allclose(y[:, 1], 0.5)


def test_menus_and_waiting_are_left_out():
    y = np.zeros((300, 3), np.float32)
    y[200:, 1] = 1
    assert not d.driving(y)[:140].any() and d.driving(y)[160:].all()


def _wavy(n=2000):
    t = np.arange(n)
    real = np.where(t % 40 < 20, 0, np.where(t // 40 % 2, 0.6, -0.6))
    return np.stack([real, np.ones(n), np.zeros(n)], 1).astype(np.float32)


def test_repeating_the_last_moment_or_one_side_does_not_pass():
    y = _wavy()
    assert d.passed(d.score(y[:, 0], y))
    late = np.concatenate([np.zeros(6), y[:-6, 0]]) + 1e-6
    assert d.score(late, y)["start_side_right"] <= 0.55 and not d.passed(
        d.score(late, y)
    )
    assert not d.passed(d.score(np.full(len(y), 0.3), y))


def test_it_learns_a_road_it_can_see():
    pytest.importorskip("torch")
    rng, n = np.random.default_rng(0), 400
    side = np.repeat(rng.choice([-0.6, 0.6], n // 10 + 1), 10)[:n]
    pics = rng.integers(0, 40, (n, d.H, d.W, 3), np.uint8)
    for i, v in enumerate(side):
        pics[i, 30:80, 130:170] += np.uint8(180) if v > 0 else np.uint8(0)
        pics[i, 30:80, 20:60] += np.uint8(180) if v < 0 else np.uint8(0)
    y = np.stack([side, np.ones(n), np.zeros(n)], 1).astype(np.float32)
    net = d.fit([(pics, y, np.arange(d.AGO, 300))], 12, "cpu", say=lambda *a, **k: None)
    seen = d.steer_of(net, pics, np.arange(310, n), "cpu")
    assert (np.sign(seen) == np.sign(side[310:])).mean() > 0.9
