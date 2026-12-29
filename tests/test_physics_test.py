"""The small experiment "does physics help": pictures, answers and verdict (devtools/open_world/physics_test.py)."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools/open_world"))

import physics_test as t  # noqa: E402
import physics_verdict as v  # noqa: E402


class _Land:
    goal = (0.0, 100.0)
    wall = [(-3, 3, 2, 3)]
    hole = [(-30, -20, -30, 30)]


def test_metres_come_from_the_world():
    scene = t.Scene(_Land(), 1)
    far = scene.metres((0.0, 0.0), 0.0)
    assert far[t.SIDES.index(0)] == pytest.approx(2.0, abs=0.3)
    assert scene.metres((0.0, 5.0), 0.0)[2] > 13  # nothing ahead behind the wall
    # turned left, the hole is about 20 m away: out of reach; stepping nearer it is seen
    assert scene.metres((-15.0, 0.0), 90.0)[2] == pytest.approx(5.0, abs=0.3)


def test_the_teacher_walks_round_a_wall():
    teacher = t.Teacher(t.Scene(_Land(), 1))
    assert abs(teacher.way((0.0, 0.0))) > 20
    assert abs(teacher.way((0.0, 20.0))) < 10
    assert teacher.way((-25.0, 0.0)) is None  # inside the hole


def test_the_verdict_needs_a_clear_gain():
    def rows(full):
        return [
            {"lessons": n, "seed": 0, "world": w, "keys": "fell", "physics": "fell"}
            | {"full": "arrived" if w < full else "fell"}
            for n in (300, 1000, 3000)
            for w in range(20)
        ]

    assert v.judge(rows(10))["helps"] is True
    assert v.judge(rows(1))["helps"] is False
