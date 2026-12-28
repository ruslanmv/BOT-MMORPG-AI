"""Edges of drops: the labels from the height of the ground (no game)."""

import math
import random
import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "edge_eyes"))
import veloren_edges as v  # noqa: E402
import luanti_edges as e  # noqa: E402

NORTH, EAST = 0.0, -math.pi / 2  # yaw 0 looks to +z, the yaw grows to the left


def land(rule):
    return np.array([[rule(x, z) for x in range(40)] for z in range(40)], float)


def test_a_cliff_is_an_edge_and_only_that_way():
    h = land(lambda x, z: 20 if z < 24 else 5)
    kind, far = e.edge(h, 20, 20, NORTH)
    assert (kind, far) == (
        "edge",
        3.5,
    )  # the border of the last block; it was 2.5 or 3.0 before 2026-12-28
    assert e.edge(h, 20, 20, NORTH + math.pi)[0] == "open"
    assert e.edge(h, 20, 20, EAST)[0] == "open"


@pytest.mark.parametrize("at", range(6, 14))
@pytest.mark.parametrize("gap", range(1, 9))
def test_the_brink_is_where_it_is_from_every_place(at, gap):
    h = land(lambda x, z: 20 if z < at + gap else 5)
    assert e.edge(h, 20, at, NORTH) == ("edge", gap - 0.5)
    assert e.edge(h[::-1], 20, 39 - at, NORTH + math.pi) == ("edge", pytest.approx(gap - 0.5, abs=0.26))  # fmt: skip
    assert e.edge(h.T, at, 20, EAST) == ("edge", pytest.approx(gap - 0.5, abs=0.26))
    slant, far = e.edge(h, 20, at, NORTH + math.pi / 4)
    true = (gap - 0.5) * math.sqrt(2)
    assert (slant == "edge" and true <= far + 0.01 < true + 0.27) or true > e.FAR - 0.25


def test_a_slope_a_low_step_and_a_far_cliff_are_no_edges():
    assert e.edge(land(lambda x, z: 40 - z), 20, 20, NORTH)[0] == "open"
    assert e.edge(land(lambda x, z: 20 if z < 24 else 17), 20, 20, NORTH)[0] == "open"
    assert e.edge(land(lambda x, z: 20 if z < 34 else 5), 20, 20, NORTH)[0] == "open"


def test_two_high_steps_together_are_a_fall():
    h = land(lambda x, z: 20 if z < 23 else 17 if z < 24 else 14)
    assert e.edge(h, 20, 20, NORTH)[0] == "edge"


def test_a_wall_before_the_cliff_keeps_her_safe():
    h = land(lambda x, z: 20 if z < 22 else 24 if z < 24 else 2)
    assert e.edge(h, 20, 20, NORTH)[0] == "wall"


def test_left_and_right_are_not_mixed_up():
    h = land(
        lambda x, z: 20 if x < 23 else 5
    )  # the cliff is in the east, on the right of north
    left, _, right = (e.edge(h, 20, 20, NORTH - math.radians(w)) for w in e.WAYS)
    assert right[0] == "edge" and left[0] == "open"


def test_the_numbers_count_what_the_rule_says():
    n = pytest.importorskip("edge_net")
    y, far = np.array([[1, 1, 0], [0, -1, 0]]), np.array([[2.0, 5, 0], [0, 8, 0]])
    p = np.array([[0.9, 0.2, 0.1], [0.6, 0.99, 0.3]])
    r = n.numbers(p, y, far, 0.5)
    assert (r["edges"], r["found"], r["close_edges"], r["close_found"]) == (2, 0.5, 1, 1.0)  # fmt: skip
    assert r["no_edge"] == 3 and r["false_alarms"] == 0.333


def test_room_for_the_camera_behind_her():
    high = np.zeros((40, 40))
    assert e.room(high, 20, 20, 0.0, 0.4)
    high[17, 20] = 6.0  # yaw 0 looks to +z: this wall is behind her
    assert not e.room(high, 20, 20, 0.0, 0.4)
    assert e.room(high, 20, 20, np.pi, 0.4)  # and now in front of her
    high[17, 20] = np.nan
    assert not e.room(high, 20, 20, 0.0, 0.4)


def patch(high):
    """questbot's words for a field of heights [y, x] around the feet."""
    return {"h": [int(v) for v in high.ravel()], "w": [0] * high.size}


def test_veloren_left_is_left_and_metres_are_right():
    high = np.zeros((25, 25))
    high[
        :, :9
    ] = -13  # x is 4 blocks or more to the west: the ground is gone there (its brink at x = -3)
    o = {**patch(high), "pos": [100.5, 50.5, 7.0]}
    x, y = v.spot(o)
    north = v.ways(v.ground(o), x, y, 0.0)  # looking to +y, west is left
    assert [k for k, _ in north] == ["edge", "open", "open"]
    assert north[0][1] == pytest.approx(3.5 * math.sqrt(2), abs=0.26)
    west = v.ways(v.ground(o), x, y, -math.pi / 2)
    assert west[1][0] == "edge"
    assert west[1][1] == pytest.approx(3.5, abs=0.26)
    o["w"] = [1] * 625
    assert {k for k, _ in v.ways(v.ground(o), x, y, 0.0)} == {"unknown"}


def test_veloren_walk_keeps_pictures_with_the_right_labels(tmp_path):
    """A pretend game: a ridge along y, 3 blocks wide on each side, walked by a stand-in for the headless player."""

    class Clock:
        t = 0.0

        def time(self):
            return self.t

        def sleep(self, s):
            self.t += s

    clock = Clock()

    class Feet:
        y = 0.5

        def wait_obs(self, _):
            clock.t += 0.2
            self.y += 0.8
            x = np.arange(-12, 13)
            high = np.where(np.abs(x) > 3, -13, 0)[None].repeat(25, 0)
            return {**patch(high), "pos": [0.5, self.y, 9.0], "ground": True, "water": False, "teacher": [0, 1, 0, 1]}  # fmt: skip

        def send(self, **_):
            pass

    class Eyes:
        pos, heading = (0, 0, 0), 0.0

        def send(self, **c):
            self.pos = tuple(c.get("go", self.pos))
            if "look" in c:
                self.heading = math.atan2(*c["look"])

        def next(self):
            return types.SimpleNamespace(picture=np.zeros((90, 160, 3), np.uint8), pos=self.pos, heading=self.heading, dead=False)  # fmt: skip

    rows = v.world(Feet(), Eyes(), tmp_path, random.Random(1), 60, 12, clock)
    assert len(rows) == 12 and all((tmp_path / r["file"]).exists() for r in rows)
    for r in rows:
        for w, (kind, m) in zip((-45, 0, 45), r["ways"]):
            side = abs(math.sin(r["heading"] + math.radians(w)))
            brink = 3.5 / side if side > 1e-6 else 99
            if brink < 8:
                assert kind == "edge" and m == pytest.approx(brink, abs=0.3)
            elif brink > 10:
                assert kind == "open"


def test_the_one_call_for_the_explorer_says_dont_know_until_its_test_has_passed(tmp_path, monkeypatch):  # fmt: skip
    import hashlib
    import json

    import edge_judge as judge
    import torch

    picture = np.random.default_rng(0).integers(0, 255, (360, 640, 3), np.uint8)
    nothing = dict.fromkeys((-45, 0, 45), judge.UNKNOWN)
    w, p = tmp_path / "w.pt", tmp_path / "passed.json"
    torch.save({"state": judge.en.WayEyes(wide=judge.en.WIDE).state_dict(), "limit": 0.4}, w)  # fmt: skip
    assert judge.load(w, p)(picture) == nothing
    p.write_text(json.dumps({"pass": True, "sha256": "other weights"}))
    assert not judge.load(w, p).checked
    p.write_text(json.dumps({"pass": True, "sha256": hashlib.sha256(w.read_bytes()).hexdigest()}))  # fmt: skip
    eyes = judge.load(w, p)
    assert eyes.checked and set(eyes(picture)) == {-45, 0, 45}
    monkeypatch.setattr(judge.en, "judge", lambda m, x: np.array([[0.5, 0.3, 0.1]]))
    assert eyes(picture) == {-45: "edge", 0: judge.UNKNOWN, 45: "free"}
    assert eyes(np.zeros((360, 640, 3), np.uint8)) == nothing
    assert eyes(None) == nothing
