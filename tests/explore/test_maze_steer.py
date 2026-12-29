"""Learned walking: the teacher's moves lead to the next place, keys are held for the right time, final mazes stay out."""

import sys
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_steer as S  # noqa: E402
from maze import STEP, Maze  # noqa: E402


@pytest.mark.parametrize(
    "done,side,turned", [(-0.5, 0.6, 15), (0.0, -0.6, -20), (1.7, 0.3, 5)]
)
def test_the_teacher_walks_to_the_middle_of_the_next_place(done, side, turned):
    for _ in range(12):  # 1.2 seconds
        ahead, right, turn, shut = S.teacher(done, side, turned, True)
        assert not shut and 0 <= ahead <= S.SIGHT and abs(right) <= S.FULL
        done, side, turned = done + min(ahead, S.FULL), side + right, turned + turn
    assert done == pytest.approx(S.CORRIDOR) and abs(side) < 1e-6 and abs(turned) < 1e-6


def test_the_teacher_does_not_walk_into_a_shut_way():
    assert S.teacher(0.2, 0.0, 0.0, False) == (0.0, 0.0, 0.0, 1.0)


def test_recorded_spots_say_correctly_which_ways_are_shut():
    maze = Maze(31001)
    got = list(S.spots(maze, 200, np.random.default_rng(0)))
    for c, way, done, side, _turned, is_open in got:
        dx, dy = STEP[way]
        assert is_open == ((c[0] + dx, c[1] + dy) in maze.open(c))
        assert abs(side) <= 0.65 and done <= (3.5 if is_open else 0.65)
    assert {g[5] for g in got} == {True, False}


def test_keys_are_held_for_their_share_of_a_decision():
    log = []

    class Game:
        def key_down(self, k):
            log.append((k, 1, time.perf_counter()))

        def key_up(self, k):
            log.append((k, 0, time.perf_counter()))

    w = S.Walker(Game(), None, S.Steer(), None)
    held = w.press({"w": 1.0, "a": 0.5}, set(), time.perf_counter() + S.TICK)
    assert held == {"w"} and [(k, d) for k, d, _ in log if k == "a"] == [
        ("a", 1),
        ("a", 0),
    ]
    t = {(k, d): at for k, d, at in log}
    assert 0.045 <= t["a", 0] - t["a", 1] < 0.09
    assert w.press({}, held, time.perf_counter()) == set() and log[-1][:2] == ("w", 0)


def test_only_training_and_check_mazes_are_recorded(tmp_path):
    with pytest.raises(SystemExit):
        S.main(["record", "--seeds", "33001-33002", "--out", str(tmp_path)])


def test_it_notices_that_it_hangs_on_a_corner():
    class Game:
        def key_down(self, k):
            pass

        key_up = key_down

    class Net(S.nn.Module):
        def forward(self, _x, _steps):
            return S.torch.tensor([[1.2, 0.0, 0.0, -5.0]])  # "keep walking"

    same = np.full((90, 160, 3), 90, np.uint8)
    there, walked = S.Walker(Game(), None, Net(), lambda: same).walk()
    assert not there and walked < 2.5
