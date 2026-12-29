"""Explore engine: labels for the training pictures come out right, and the final's mazes are never recorded."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_record as record  # noqa: E402
from maze import STEP, Maze  # noqa: E402


def test_open_ways_have_room_ahead_and_shut_ones_do_not():
    m = Maze(31001)
    walls = {(x, z) for x, z, _t in m.blocks()}
    for c in m.cells():
        x, z = m.centre(c)
        for way, (dx, dz) in enumerate(STEP):
            free = record.ahead(m, walls, x, z, way)
            assert (free > 2.5) == ((c[0] + dx, c[1] + dz) in m.open(c))


def test_landmarks_repeat_and_stand_in_walls():
    m = Maze(31001)
    marks = m.marks()
    walls = {(x, z) for x, z, _t in m.blocks()}
    assert marks == Maze(31001).marks() and all((x, z) in walls for x, z, _k in marks)
    assert (
        len({k for *_x, k in marks}) < len(marks) / 2
    )  # few kinds: places can look alike


def test_the_final_mazes_are_refused(tmp_path):
    pytest.importorskip("numpy")
    source = (Path(record.__file__)).read_text(encoding="utf-8")
    assert "if hi >= 37000" in source
    sys.modules.setdefault(
        "maze_world", type(sys)("maze_world")
    ).MazeWorld = None  # no game needed for this check
    try:
        with pytest.raises(SystemExit):
            record.main(["--seeds", "36999-37001", "--out", str(tmp_path)])
    finally:
        sys.modules.pop("maze_world", None)
