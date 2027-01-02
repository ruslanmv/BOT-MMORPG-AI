"""Play the real v2 inference code against an in-memory practice session."""

import hashlib
import json
import time

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import (
    factory_preview,
    packages,
    volley_attack,
    volley_driver,
    volley_render,
    volley_second,
)
from bot_mmorpg.plugins.gameplay.play import PlayError, PlayManager
from devtools.blobby_volley.app_check import POLICY, POLICY_V2, verify_play_v2

GAME = "blobby_volley_v2"


@pytest.fixture
def practice(tmp_path, monkeypatch):
    folder = tmp_path / factory_preview.FOLDER / GAME
    folder.mkdir(parents=True)
    layers = [np.zeros(shape).tolist() for shape in volley_attack.SHAPES]
    layers[-1] = [0, 0, 1, 0, 1]
    student = dict(
        schema=volley_attack.SCHEMA, features=list(volley_attack.FIELDS), layers=layers
    )
    weights = json.dumps(student).encode()
    digest = hashlib.sha256(weights).hexdigest()
    report = json.dumps(
        dict(
            game=GAME, schema="factory-score.v1", verdict="PASS", weights_sha256=digest
        )
    ).encode()
    (folder / "student.json").write_bytes(weights)
    (folder / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS, GAME, (digest, hashlib.sha256(report).hexdigest())
    )
    sessions = []

    class Practice:
        def __init__(self, seed, *, cancel):
            assert not cancel()
            self.seed = seed
            self.closed = False
            self.state = dict(
                tick=0,
                raw=[0] * 24,
                done=False,
                won=False,
                timeout=False,
                score=0,
                rival=0,
                side="left",
                opponent={17: "axji-0-2", 18: "reduced"}[seed],
            )
            sessions.append(self)

        def step(self, move, jump):
            assert (move, jump) == (1, 1)
            tick = self.state["tick"] + 1
            self.state.update(
                tick=tick, done=(tick == 60 and self.seed == 17), rival=tick // 20
            )
            return self.state

        def close(self):
            self.closed = True

    monkeypatch.delenv("BOTMMO_BLOBBY_ENGINE", raising=False)
    monkeypatch.setattr(volley_second, "Session", Practice)
    monkeypatch.setattr(volley_second, "checked_engine", lambda: None)
    monkeypatch.setattr(volley_render, "ready", lambda: None)
    return folder, sessions


def test_v2_authenticated_practice_and_cancel(tmp_path, practice, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    image = pytest.importorskip("PIL.Image")
    monkeypatch.setattr(
        volley_driver,
        "render",
        lambda state: image.new("RGB", (20, 15), (10, state["tick"] % 256, 200)),
    )
    _, sessions = practice
    result = verify_play_v2(tmp_path)
    assert result["verdict"] == "PASS", result
    assert result["policy_id"] == POLICY_V2 and result["live_motion"]
    assert result["practice"]["outcome"] == "AI lost 0–3 vs axji-0-2"
    assert result["stop"] == "stopped"
    assert [s.seed for s in sessions] == [17, 18]
    assert all(s.closed for s in sessions)
    assert not packages.scan(tmp_path)


def test_v2_requires_its_own_pinned_pass(tmp_path, practice, monkeypatch):
    folder, sessions = practice
    manager = PlayManager(tmp_path)
    weights, _ = factory_preview.PINS[GAME]
    monkeypatch.delitem(factory_preview.PINS, GAME)
    assert not packages.register_installed(manager, tmp_path)
    path = folder / "report.json"
    original = json.loads(path.read_bytes())
    for update in (dict(game="blobby_volley"), dict(verdict="FAIL")):
        report = json.dumps({**original, **update}).encode()
        path.write_bytes(report)
        monkeypatch.setitem(
            factory_preview.PINS, GAME, (weights, hashlib.sha256(report).hexdigest())
        )
        assert not packages.register_installed(manager, tmp_path)
    assert not sessions


@pytest.mark.parametrize("change", ["student.json", "report.json", "engine", "art"])
def test_start_rechecks_second_build(tmp_path, practice, monkeypatch, change):
    folder, sessions = practice
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    assert row["policy_id"] == POLICY_V2 and row["origin"] == "factory"
    assert "blobby_volley" not in factory_preview.PINS
    with pytest.raises(PlayError):
        manager.start(POLICY)
    with pytest.raises(PlayError):
        manager.start(POLICY_V2, online=True)

    def unavailable():
        raise ValueError("Changed file")

    if change == "engine":
        monkeypatch.setattr(volley_second, "checked_engine", unavailable)
    elif change == "art":
        monkeypatch.setattr(volley_render, "ready", unavailable)
    else:
        (folder / change).write_bytes(b"{}")
    assert not packages.register_installed(manager, tmp_path)
    manager.start(POLICY_V2, seed=17)
    deadline = time.monotonic() + 5
    while manager.status()["state"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert manager.status()["state"] == "error"
    assert not sessions
