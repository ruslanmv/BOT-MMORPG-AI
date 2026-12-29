"""The wait between a button press and the picture, on made-up numbers."""

import importlib.util
from pathlib import Path

import numpy as np

FILE = Path(__file__).resolve().parents[1] / "devtools/windows_pc/play_delay.py"
spec = importlib.util.spec_from_file_location("play_delay", FILE)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def _made(wait, noise=0.5, n=12, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(0, n + 2, 1 / 60)
    c = rng.random(len(t)) * noise
    presses = [1 + i + float(rng.random()) * 0.1 for i in range(n)]
    for p in presses:
        c[np.searchsorted(t, p + wait)] += 20
    return presses, t, c


def test_a_known_wait_is_found():
    r = d.delays(*_made(0.14))
    assert r["passed"] and r["used"] == 12 and 0.14 <= r["delay_s"] <= 0.16


def test_a_moving_picture_or_no_change_never_passes():
    p, t, _ = _made(0.14)
    noisy = np.random.default_rng(1).random(len(t)) * 20
    assert not d.delays(p, t, noisy)["passed"]
    still = d.delays(p, t, np.zeros(len(t)))
    assert not still["passed"] and still["picture_did_not_change"] == 12


def test_a_small_highlight_is_seen():
    a = np.full(d.W * d.H, 20, np.int16)
    b = a.copy().reshape(d.H, d.W)
    b[80:90, 40:60] = 60
    assert d.moved(a, a) == 0 and d.moved(b.ravel(), a) == 40
