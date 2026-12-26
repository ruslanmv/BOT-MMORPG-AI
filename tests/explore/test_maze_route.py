"""The old method as a fair opponent: its teacher walks the line and turns the right way."""

import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
from maze_route import TURN_MAX, aim  # noqa: E402


def test_the_teacher_turns_towards_the_line_and_round_the_corner():
    line = [(0.0, 0.0), (0.0, 9.0), (9.0, 9.0)]  # north, then east
    assert aim(line, (0, 0), 0.0) == (True, 0.0)
    walk, turn = aim(line, (1.0, 1.0), 0.0)  # right of the line: turn left
    assert walk and turn < 0
    walk, turn = aim(line, (0.0, 8.8), 0.0)  # at the corner: east is to the right
    assert not walk and turn == TURN_MAX
    assert aim(line, (3.0, 9.0), math.pi / 2)[0]


def test_the_teachers_compass_agrees_with_the_mazes_directions():
    from maze import STEP
    from maze_play import TURN

    for (dx, dz), turn in zip(STEP, TURN):  # the first lessons failed on a quarter turn
        off = math.radians(turn + 90) - math.atan2(dx, dz)
        assert abs(math.sin(off)) < 1e-9 and math.cos(off) > 0
