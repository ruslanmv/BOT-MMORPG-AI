"""Explore engine's eyes: shapes, the way a maze file is read, and one single picture as the destination."""

import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_eyes as E  # noqa: E402
from maze_memory import Memory  # noqa: E402


def test_views_are_paired_cell_by_cell_and_the_measure_works(tmp_path):
    rnd = np.random.default_rng(0)
    cells, takes = [(x, y) for y in range(2) for x in range(3)], 2
    cell = [c for c in cells for _ in range(takes) for _w in range(4)]
    n = len(cell)
    np.savez(tmp_path / "31001.npz", pics=rnd.integers(0, 255, (n, 90, 160, 3), dtype=np.uint8), cell=np.array(cell),
             way=np.tile(np.arange(4), n // 4), open=rnd.random(n) > 0.5, ahead=rnd.random(n) * 20)  # fmt: skip
    data = E.load(tmp_path)
    assert data[0]["takes"] == takes and data[0]["seed"] == 31001
    looks, opened, metres = E.look(E.Eyes(), data[0])
    assert looks.shape == (6, 2, 256) and opened.shape == metres.shape == (6, 2, 4)
    assert np.allclose(np.linalg.norm(looks, axis=2), 1, atol=1e-5)
    assert E.measure(E.Eyes(), data)["places"] == 6


def test_one_picture_of_one_way_finds_the_place():
    rnd = np.random.default_rng(1)
    views = rnd.normal(size=(3, 4, 16))
    views /= np.linalg.norm(views, axis=2, keepdims=True)
    m = Memory()
    for i in range(3):
        m.arrive(views[i].ravel(), [0, 1], (1, 0))
        m.leave(0)
    m.set_goal(views[1, 2])  # seen looking north, nothing says so
    assert m.goal_place() == 1
