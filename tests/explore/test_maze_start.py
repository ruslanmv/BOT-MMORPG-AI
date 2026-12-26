"""No player starts blind: the clock waits until the game shows a picture."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_play as P  # noqa: E402


class Screen:
    """Plain blue for the first ``empty`` looks, then a real picture."""

    def __init__(self, empty):
        self.empty, self.n = empty, 0
        self.real = np.random.default_rng(1).integers(0, 255, (36, 64, 3), np.uint8)

    def shot(self):
        self.n += 1
        return np.full_like(self.real, 120) if self.n <= self.empty else self.real


def test_it_waits_for_the_first_real_picture():
    w = Screen(empty=8)
    assert (P.settled(w, quiet=0.2) == w.real).all()


def test_a_plain_wall_at_the_start_does_not_stop_the_test():
    w = Screen(empty=10**6)
    assert P.settled(w, at_most=0.5, must=False) is not None
    with pytest.raises(RuntimeError):
        P.settled(w, at_most=0.5)


def test_both_players_start_with_it():
    for name in ("maze_play.py", "maze_route.py"):
        src = Path(P.__file__).with_name(name).read_text(encoding="utf-8")
        assert "settled(w,at_most=5.0,must=False)" in "".join(src.split())
