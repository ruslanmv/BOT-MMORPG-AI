"""The rule of the terrain test (docs/experts-design.md, "Second test") is judged as written."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).parents[1] / "devtools" / "outdoor_obstacles"))
import terrain_test as t  # noqa: E402


def _run(edge=0.93, wall=0.92, water=0.95, ways=150):
    a = lambda v: {"auc": v}  # noqa: E731
    return {
        "plain": {"wall": a(0.92), "edge": a(0.91)},
        "terrain": {"wall": a(wall), "edge": a(edge)},
        "water on plain": {"water": a(0.90)},
        "water on terrain": {"water": a(water)},
        "water alone": {"water": {"auc": 0.96, "not_open": ways}},
    }


def test_the_rule():
    ok = t.verdict([_run()] * 3)
    assert ok["terrain helps"] and ok["adding later works"]
    assert not t.verdict([_run()] * 2)["terrain helps"]
    assert not t.verdict([_run(edge=0.915)] * 3)["terrain helps"]
    assert not t.verdict([_run(edge=0.97), _run(edge=0.97), _run(edge=0.90)])["terrain helps"]  # fmt: skip
    assert not t.verdict([_run(wall=0.90)] * 3)["terrain helps"]
    assert not t.verdict([_run(water=0.93)] * 3)["adding later works"]
    assert "no verdict" in t.verdict([_run(ways=40)] * 3)["adding later works"]


def test_a_height_becomes_four_answers():
    assert t.high(2.0) == ([1.0, 1.0, 0.0, 0.0], 1.0)
    assert t.high(-5.0) == ([0.0, 0.0, 1.0, 1.0], 1.0)
    assert t.high("wet")[1] == 0.0 and t.high(None)[1] == 0.0
