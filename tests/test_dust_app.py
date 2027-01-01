"""Private Dust Racing 2D preview. No native engine, network or real game files."""

import hashlib
import json
import threading
import time
from types import SimpleNamespace

import pytest

from bot_mmorpg.plugins.gameplay import dust_driver, factory_preview, packages
from bot_mmorpg.plugins.gameplay.games import dust_racing
from bot_mmorpg.plugins.gameplay.play import PlayError, PlayManager
from devtools.dust_racing.app_check import POLICY, verify_play

pytest.importorskip("PIL")
pytest.importorskip("numpy")
GAME = "dust_racing"


class Session:
    def __init__(self, seed):
        self.seed = seed
        self.actions = []
        self.closed = False
        self.look = None  # called with the tick before a step
        self.state = dict(
            track="ring" if seed == 17 else "infinity",
            route=((0, 0), (100, 0), (100, 200), (0, 200)),
            x=0,
            y=0,
            angle=0,
            yaw=0,
            kmh=0,
            tick=0,
            target=0,
            progress=0,
            lap=0,
            offroad=False,
            done=False,
        )

    def step(self, steer, gas, brake):
        assert not self.closed
        if self.look:
            self.look(self.state["tick"])
        self.actions.append((steer, gas, brake))
        tick = self.state["tick"] + 2
        done = tick >= 54 and self.seed != 18
        self.state.update(
            x=tick,
            tick=tick,
            kmh=100 if tick >= 6 else 0,
            progress=min(tick // 13, 4),
            done=done,
            lap=int(done and self.seed == 17),
        )
        return self.state

    def close(self):
        assert not self.closed
        self.closed = True


@pytest.fixture
def practice(tmp_path, monkeypatch):
    folder = tmp_path / factory_preview.FOLDER / GAME
    folder.mkdir(parents=True)
    # Exercise the real network loader and both heads, with one active speed unit.
    layers = [
        {"w": [[0] * n for _ in range(m)], "b": [0] * m}
        for n, m in zip(dust_driver.WIDTHS, dust_driver.WIDTHS[1:])
    ]
    layers[0]["w"][0][2] = 1
    layers[1]["w"][0][0] = 1
    layers[2]["w"][3][0] = 1
    layers[2]["b"] = [0, 0, 1, 0, 0, 0.5]
    data = json.dumps(dict(format="dust-mlp.v1", layers=layers)).encode()
    weights = hashlib.sha256(data).hexdigest()
    report = json.dumps(
        dict(
            schema="factory-score.v1",
            game=GAME,
            verdict="PASS",
            weights_sha256=weights,
        )
    ).encode()
    (folder / "student.json").write_bytes(data)
    (folder / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS, GAME, (weights, hashlib.sha256(report).hexdigest())
    )
    sessions = []

    monkeypatch.setenv("DISPLAY", ":test")
    monkeypatch.setenv("BOTMMO_DUST_HEADLESS", "1")

    def launch(seed, *, show, cancel):
        assert not show and not cancel()
        sessions.append(Session(seed))
        return sessions[-1]

    monkeypatch.setattr(dust_driver, "Session", launch)
    monkeypatch.setattr(dust_driver, "engine_path", lambda: tmp_path)
    return SimpleNamespace(folder=folder, sessions=sessions)


def test_private_authenticated_play_lap_then_stop(tmp_path, practice, monkeypatch):
    """The lap waits at two places until the app has shown it, so a slow computer sees it move too."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    shown = {20: threading.Event(), 40: threading.Event()}
    live = dust_racing.DustAdapter.live

    def watched(adapter):
        view = live(adapter)
        if view.get("tick") in shown:
            shown[view["tick"]].set()
        return view

    monkeypatch.setattr(dust_racing.DustAdapter, "live", watched)
    launch = dust_driver.Session

    def patient(seed, **kwargs):
        session = launch(seed, **kwargs)
        if seed == 17:
            session.look = lambda tick: tick in shown and shown[tick].wait(60)
        return session

    monkeypatch.setattr(dust_driver, "Session", patient)
    result = verify_play(tmp_path)
    assert result["verdict"] == "PASS", result
    assert result["practice"]["seconds"] == 0.9 and result["live_motion"]
    assert result["stop"] == "stopped"
    assert [s.seed for s in practice.sessions] == [17, 18]
    assert all(s.closed for s in practice.sessions)
    assert practice.sessions[0].actions == [(1, 1, 0)] * 3 + [(1, 0, 1)] * 24
    assert not packages.scan(tmp_path)


@pytest.mark.parametrize("change", ["student.json", "report.json", "engine", "display"])
def test_discovery_launches_nothing_and_play_rechecks_pins(
    tmp_path, practice, change, monkeypatch
):
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    assert row["policy_id"] == POLICY and row["origin"] == "factory"
    with pytest.raises(PlayError):
        manager.start(POLICY, online=True)
    if change == "engine":

        def unavailable():
            raise ValueError("Unverified engine")

        monkeypatch.setattr(dust_driver, "engine_path", unavailable)
    elif change == "display":
        monkeypatch.delenv("DISPLAY")
    else:
        (practice.folder / change).write_bytes(b"{}")
    assert not packages.register_installed(manager, tmp_path)
    manager.start(POLICY)
    deadline = time.monotonic() + 5
    while manager.status()["state"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert manager.status()["state"] == "error"
    assert not practice.sessions


def test_unfinished_lap_and_release_are_honest(practice):
    adapter = dust_racing.DustAdapter()
    adapter.reset(19, "play")
    session = practice.sessions[0]
    adapter.step(adapter.neutral_action())
    assert not session.actions
    session.state.update(done=True, progress=2, tick=5400, lap=0)
    adapter.state = dict(session.state)
    status = adapter.status()
    assert (
        status["done"] and not status["success"] and "unfinished" in status["outcome"]
    )
    assert status["progress_label"] == "Infinity · 2 of 4 checkpoints"
    assert status["seconds"] == 90
    adapter.stop()
    adapter.stop()
    assert session.closed


@pytest.mark.parametrize("stage", ["start", "step"])
def test_stop_interrupts_blocked_native_io(tmp_path, practice, monkeypatch, stage):
    waiting = threading.Event()

    def launch(seed, *, show, cancel):
        assert show

        def block(*args):
            waiting.set()
            deadline = time.monotonic() + 5
            while not cancel() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert cancel()
            raise RuntimeError("Session cancelled")

        if stage == "start":
            return block()
        session = Session(seed)
        practice.sessions.append(session)
        session.step = block
        return session

    monkeypatch.delenv("BOTMMO_DUST_HEADLESS")
    monkeypatch.setattr(dust_driver, "Session", launch)
    manager = PlayManager(tmp_path, stop_timeout_s=2)
    packages.register_installed(manager, tmp_path)
    manager.start(POLICY, seed=17)
    assert waiting.wait(timeout=5)
    stopped = manager.stop()
    assert stopped["state"] == "stopped" and stopped["reason"] == "cancelled"
    assert "error" not in stopped and all(s.closed for s in practice.sessions)
