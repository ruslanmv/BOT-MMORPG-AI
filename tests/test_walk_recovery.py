"""Offline M1 control fixtures. No game process, map or walking checkpoint."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from devtools.open_world.recovery import (
    Walk,
    WalkSupervisor,
    marker_bearing,
    walk_label,
)

OW = Path(__file__).resolve().parents[1] / "devtools" / "open_world"


def load_tool(name):
    """The repository dev tools use bare imports of game and world. Isolate those."""
    path = list(sys.path)
    saved = {k: sys.modules.pop(k, None) for k in ("world", "game", "recovery")}
    try:
        spec = importlib.util.spec_from_file_location("ow_" + name, OW / (name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = path
        for key, value in saved.items():
            sys.modules.pop(key, None)
            if value is not None:
                sys.modules[key] = value


def picture(x=None):
    im = Image.new("RGB", (640, 360), (40, 90, 30))
    if x is not None:
        mark = (
            Image.open(OW / "aiquest" / "textures" / "aiquest_marker.png")
            .convert("RGBA")
            .resize((16, 16))
        )
        im.paste(mark, (x, 92), mark)
    return np.asarray(im)


def test_native_bearing():
    pytest.importorskip("cv2")
    marker = load_tool("walk").find_marker
    assert marker_bearing(picture(), marker) is None
    assert 17 < marker_bearing(picture(392), marker) < 19
    assert -19 < marker_bearing(picture(232), marker) < -17


class FakeWalkNet:
    def __init__(self, result=(0, True, False)):
        self.result = result
        self.resets = self.calls = 0

    def reset_stream(self):
        self.resets += 1

    def stream(self, data):
        assert data.shape == (90, 160, 3)
        self.calls += 1
        return self.result


def test_stall_reverses_alternates_and_stops():
    net = FakeWalkNet()
    agent = WalkSupervisor(net, lambda _: None, clock=lambda: t)
    rgb = picture()
    actions = []
    for i in range(65):
        t = i / 10
        assert agent.step(rgb, lambda a: actions.append(a.keys()), lambda: True)
    assert actions[0] == {"w"}
    assert {"s", "space"} in actions
    assert actions.index({"d"}) < actions.index({"a"})
    assert agent.mode == "stop" and actions[-1] == set()
    t += 1
    assert agent.propose(rgb) == Walk() and agent.mode == "stop"
    agent.reset()
    assert agent.propose(rgb).keys() == {"w"}


def test_gap_resets_cache_and_preserves_attempt_budget():
    t = 0
    net = FakeWalkNet()
    agent = WalkSupervisor(net, lambda _: None, clock=lambda: t)
    rgb = picture()
    for i in range(9):
        t = i / 10
        agent.step(rgb, lambda a: None, lambda: True)
    assert agent.strikes == 1
    t = 1.5
    assert agent.step(rgb, lambda a: None, lambda: True) and agent.previous == Walk()
    assert agent.mode == "gap" and net.resets == 2 and agent.strikes == 1
    t = 1.6
    assert agent.propose(rgb).keys() == {"w"}


def test_idle_search_is_bounded():
    t = 0
    agent = WalkSupervisor(
        FakeWalkNet((0, False, False)), lambda _: None, clock=lambda: t
    )
    rgb = picture()
    assert agent.propose(rgb).turn == 12
    for i in range(1, 32):
        t = i / 10
        action = agent.propose(rgb)
    assert agent.mode == "stop" and action == Walk()


def test_clean_recovery_label_and_action_override():
    reverse = walk_label(3, False, True)
    assert reverse.keys() == {"s", "space"}
    assert walk_label(75, True, False) == Walk(turn=40)
    assert walk_label(20, True, False).keys() == {"w", "space"}


def test_no_action_if_time_expires_during_inference():
    flag = iter((True, False))
    net = FakeWalkNet()
    agent = WalkSupervisor(net, lambda _: None)
    assert not agent.step(
        picture(), lambda _: pytest.fail("sent after deadline"), lambda: next(flag)
    )
    assert agent.previous == Walk() and net.calls == 1


def test_repo_walker_screen_interface():
    pytest.importorskip("cv2")
    pytest.importorskip("torchvision")
    net = load_tool("learn").Walker().eval()
    agent = WalkSupervisor(net, load_tool("walk").find_marker)
    action = agent.propose(picture(392))
    assert isinstance(action, Walk) and abs(action.turn) <= 40
    assert len(net._cache) == 1


@pytest.mark.parametrize("fail", [False, True])
def test_walker_releases_keys_and_rejects_late_arrival(tmp_path, monkeypatch, fail):
    from contextlib import nullcontext
    from types import SimpleNamespace

    walk = load_tool("walk")
    stopped = []
    sent = []

    def quest(command, **kwargs):
        if command == "where":
            if fail:
                raise TimeoutError("referee")
            return dict(done=True, x=1, y=1, z=1, dist=2, seconds=120.001)

    host = SimpleNamespace(
        supervisor=WalkSupervisor(FakeWalkNet(), lambda _: None),
        send=sent.append,
        stop=lambda: stopped.append(True),
    )
    game = SimpleNamespace(cmd=lambda *a, **kw: None, shot=picture, quest=quest)
    monkeypatch.setattr(walk, "World", lambda *a, **kw: nullcontext(game))
    monkeypatch.setattr(walk, "Student", lambda *a: host)
    monkeypatch.setattr(walk.time, "sleep", lambda _: None)
    place = dict(
        x=1, y=2, z=3, yaw=0, goal=[5, 7, 9], seed=23001, straight_m=90, way_m=120
    )
    if fail:
        with pytest.raises(TimeoutError):
            walk.one(place, "supervised", tmp_path, ":96")
    else:
        row = walk.one(place, "supervised", tmp_path, ":96")
        assert not row["arrived"] and row["mode_changes"][0][1] == "follow"
    assert stopped == [True] and sent[0].keys() == {"w"}
