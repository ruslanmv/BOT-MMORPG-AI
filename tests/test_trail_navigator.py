"""Only generated terrain and simple walking histories. No game input."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map"))
import trail_navigator as nav  # noqa: E402


def graph(points, starts=(0,), walls=(), water=None):
    clear = np.ones((180, 180), bool)
    if water is not None:
        clear[:, water] = False
    return nav.make_graph(
        dict(visited=points, starts=starts, walls=walls),
        np.zeros(2),
        np.array([3, 3]),
        np.array([15, 15]),
        clear,
        clear,
    )


def test_connected_road_and_explicit_goal():
    g, s = graph([(i, 0) for i in range(25)])
    paths = nav.choices(g, s, (0, 0))
    assert paths[0] == [(i, 0) for i in range(25)]
    assert nav.choices(g, s, (0, 0), (9, 0))[0][-1] == (9, 0)
    with pytest.raises(ValueError):
        nav.choices(g, s, (0, 0), (10, 9))
    with pytest.raises(ValueError):
        nav.choices(g, s, (55, 55))


@pytest.mark.parametrize("obstacle", ["break", "stream", "wall", "jump"])
def test_no_unseen_shortcut_across_gaps_or_obstacles(obstacle):
    points = [(i, 0) for i in range(25)]
    kwargs = {}
    if obstacle == "break":
        kwargs["starts"] = [0, 12]
    if obstacle == "stream":
        kwargs["water"] = 15 + 3 * 12 + 1
    if obstacle == "wall":
        kwargs["walls"] = [((6, 0), 90)]
    if obstacle == "jump":
        del points[8:16]
    g, s = graph(points, **kwargs)
    with pytest.raises(ValueError, match="unreachable"):
        nav.choices(g, s, (0, 0), (24, 0))


def test_road_preference_and_closure_change_the_route():
    g = {0: {1: 2.5, 2: 1}, 1: {3: 2.5}, 2: {4: 1}, 4: {3: 1}, 3: {}}
    assert nav.trace(nav.search(g, 0)[0], 3) == [0, 2, 4, 3]
    assert nav.trace(nav.search(g, 0, {2})[0], 3) == [0, 1, 3]


def test_replan_around_blocked_cell_and_hold_when_cut_off():
    path = [(i, 0) for i in range(11)]
    g, _ = graph(path + [(0, 0), (0, 1), (1, 1), (2, 1), (2, 0)], starts=(0, 11))
    f = nav.Follower(g, path)
    step = f.guide((0, 0), blocked=[(1, 0)])
    assert step["rerouted"] and step["target"] == (0, 1)
    assert (1, 0) not in f.path
    assert f.guide((0, 0), blocked=[(1, 0), (0, 1)])["state"] == "hold"
    assert f.guide(None)["state"] == "hold"
    assert f.guide((33, 17))["state"] == "hold"


def test_path_lock_prevents_reversals_between_parallel_tracks():
    path = [(1, i) for i in range(9)] + [(0, i) for i in range(8, 24)]
    other = [(0, i) for i in range(1, 8)]
    g, _ = graph(path + other, starts=[0, len(path)])
    follow = nav.Follower(g, path)
    for i in range(1, 18):
        step = follow.guide((0, i))
        assert not step["rerouted"] and step["target"][1] > i
    assert follow.guide((0, 23))["state"] == "arrived"


def test_synthetic_walk_reaches_turn_and_stops():
    path = [(x, 0) for x in range(12)] + [(11, y) for y in range(1, 17)]
    g, _ = graph(path)
    f = nav.Follower(g, path)
    p = np.array([0.0, 0.0])
    for _ in range(40):
        cue = f.guide(p)
        if cue["state"] == "arrived":
            break
        assert cue["state"] == "follow"
        direction = cue["target"] - p
        p += direction / max(1, np.linalg.norm(direction))
    assert cue["state"] == "arrived" and math.dist(p, path[-1]) <= 2


def test_fog_blank_map_missing_minimap_and_combat_give_no_bearing():
    blank = np.zeros((192, 192, 3), np.uint8)
    with pytest.raises(ValueError):
        nav.minimap(blank)
    with pytest.raises(ValueError):
        nav.align(blank, blank)
    assert not nav.terrain(blank)[1].any()
    assert nav.Navigator.update(None, None, None, safe=False)["state"] == "hold"


def test_local_match_requires_separate_views_and_no_competing_place(monkeypatch):
    monkeypatch.setattr(nav.rg, "look", lambda _: None)
    monkeypatch.setattr(
        nav.rg, "match", lambda seen, xy, des: nav.rg.Pose(*xy, 0, 20, 0)
    )

    def entry(v, p):
        return nav.rg.Look(np.array(v), None), np.array(p)

    one = entry([0, 0], [0, 0])
    two = entry([10, 0], [-10, 0])
    assert np.allclose(nav.locate([one, two], None)[0], (0, 0))
    for bad in ([one, one], [one, two, entry([0, 0], [12, 0])], []):
        with pytest.raises(ValueError):
            nav.locate(bad, None)
