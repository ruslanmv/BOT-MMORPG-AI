"""The drawn-route follower (devtools/outdoor_map/route.py), numbers only."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import route  # noqa: E402


def walk(r, pos=(0.0, 0.0), rocks=(), steps=600, solid=()):
    pos, path = np.array(pos, float), []
    r.begin(pos)
    for t in range(steps):
        aim = r.target(t * 0.5, pos, rocks)
        if aim is None:
            break
        d = aim - pos
        new = pos + d / max(np.hypot(*d), 1e-9)
        if all(np.hypot(*(new - q)) > 8 for q in solid):
            pos = new
        path.append(pos.copy())
    return np.array(path)


def test_checkpoints_in_order_with_a_sharp_turn():
    r = route.Route([[0, 0], [60, 0], [60, 60], [20, 25]], [1, 2, 3])
    path = walk(r)
    assert r.arrived and r.report()["checkpoints"] == "3/3" and r.worst < 15
    assert np.hypot(*(path[-1] - (20, 25))) < 10


def test_a_line_that_passes_itself_is_not_cut_short():
    r = route.Route([[0, 0], [80, 0], [80, 12], [0, 12]], [1, 2, 3])
    path = walk(r)
    assert r.arrived and path[:, 0].max() > 70


def test_goes_around_a_rock_and_comes_back():
    r = route.Route([[0, 0], [100, 0]])
    path = walk(r, rocks=[(50, 0)], solid=[(50, 0)])
    assert r.arrived and 8 < np.abs(path[:, 1]).max() < 25


def test_walked_past_a_checkpoint_is_no_crash():
    r = route.Route([[0, 0], [40, 0], [80, 0]], [1, 2])
    r.begin((0, 0))
    for t, x in enumerate(
        range(0, 70, 2)
    ):  # beside the line, too far from checkpoint 1
        r.target(t, (x, 14.0), [(60, 5)])
    assert not r.reached and r.target(99, (66.0, 14.0), [(60, 5)])[0] < 66


def test_file_scale_and_bad_files(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"points": [[5, 5], [15, 5]], "scale": 2.0}))
    r = route.Route.load(f)
    r.begin((100, 100))
    assert r.p.tolist() == [[100, 100], [120, 100]]
    for points, marks in (([[0, 0]], None), ([[0, 0], [0, 0]], None), ([[0, 0], [1, 1]], [0])):  # fmt: skip
        with pytest.raises(ValueError):
            route.Route(points, marks)


def test_temple_route_anchors_at_the_red_start_and_keeps_the_switchback():
    path = Path(route.__file__).parent / "routes" / "mondstadt_thousand_winds.json"
    r = route.Route.load(path)
    assert r.frame == "start" and r.p.shape == (52, 2)
    assert r.marks == [0, 8, 16, 27, 33, 42, 48, 51]
    assert r.p[r.marks].tolist() == [
        [373, 251],
        [463, 315],
        [559, 266],
        [674, 304],
        [706, 242],
        [812, 228],
        [767, 154],
        [794, 136],
    ]
    r.begin((10, 20))
    assert r.p[0].tolist() == [10, 20]
    assert r.p[-1].tolist() == [431, -95]
    for i, point in enumerate(r.p):
        r.target(i, point)
    assert r.arrived and r.report()["checkpoints"] == "8/8"
