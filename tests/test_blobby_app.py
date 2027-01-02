"""Private Blobby Volley 2 Play. A stub replaces the local engine and its assets."""

import hashlib
import json
import threading
import time
from types import SimpleNamespace

import pytest

from bot_mmorpg.plugins import gameplay
from bot_mmorpg.plugins.gameplay import factory_preview, packages
from bot_mmorpg.plugins.gameplay.games import blobby_volley
from bot_mmorpg.plugins.gameplay.play import PlayError, PlayManager
from devtools.blobby_volley.app_check import POLICY, verify_play

Image = pytest.importorskip("PIL.Image")
GAME = "blobby_volley"


class Practice:
    def __init__(self, seed, *, cancel):
        self.seed = seed
        self.cancel = cancel
        self.actions = []
        self.closed = False
        self.state = dict(
            tick=0,
            done=False,
            won=False,
            timeout=False,
            score=0,
            rival=0,
            side="left" if seed == 17 else "right",
            opponent="Practice Bot",
        )

    def step(self, move, jump):
        assert not self.closed
        self.actions.append((move, jump))
        tick = self.state["tick"] + 1
        self.state.update(
            tick=tick, done=(tick >= 60 and self.seed == 17), rival=min(3, tick // 20)
        )
        return self.state

    def close(self):
        assert not self.closed
        self.closed = True


@pytest.fixture
def practice(tmp_path, monkeypatch):
    folder = tmp_path / factory_preview.FOLDER / GAME
    folder.mkdir(parents=True)
    data = b'{"direction": -1}'
    weights = hashlib.sha256(data).hexdigest()
    report = json.dumps(
        dict(
            schema="factory-score.v1", game=GAME, verdict="PASS", weights_sha256=weights
        )
    ).encode()
    (folder / "student.json").write_bytes(data)
    (folder / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS, GAME, (weights, hashlib.sha256(report).hexdigest())
    )
    sessions = []

    def launch(seed, *, cancel):
        assert not cancel()
        sessions.append(Practice(seed, cancel=cancel))
        return sessions[-1]

    driver = SimpleNamespace(
        Session=launch,
        ready=lambda: True,
        load_model=lambda model: model["direction"],
        predict=lambda direction, state: (direction, int(state["tick"] % 2)),
        render=lambda state: Image.new("RGB", (20, 15), (10, state["tick"] % 256, 200)),
    )
    monkeypatch.setattr(gameplay, "volley_driver", driver, raising=False)
    return SimpleNamespace(folder=folder, sessions=sessions, driver=driver)


def test_authenticated_match_keeps_loss_and_stops_replay(tmp_path, practice):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    result = verify_play(tmp_path)
    assert result["verdict"] == "PASS", result
    assert result["live_motion"] and result["stop"] == "stopped"
    assert result["practice"]["success"] is False
    assert result["practice"]["outcome"] == "AI lost 0–3 vs Practice Bot"
    assert [s.seed for s in practice.sessions] == [17, 18]
    assert all(s.closed for s in practice.sessions)
    assert practice.sessions[0].actions == [(-1, 0), (-1, 1)] * 30
    assert not packages.scan(tmp_path)


@pytest.mark.parametrize("change", ["student.json", "report.json", "engine"])
def test_discovery_does_not_play_and_start_rechecks(tmp_path, practice, change):
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    assert row["policy_id"] == POLICY and row["origin"] == "factory"
    with pytest.raises(PlayError):
        manager.start(POLICY, online=True)
    if change == "engine":

        def unavailable():
            raise ValueError("Unverified engine")

        practice.driver.ready = unavailable
    else:
        (practice.folder / change).write_bytes(b"{}")
    assert not packages.register_installed(manager, tmp_path)
    manager.start(POLICY)
    deadline = time.monotonic() + 5
    while manager.status()["state"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert manager.status()["state"] == "error"
    assert not practice.sessions


def test_score_from_right_side_and_time_limit(practice):
    adapter = blobby_volley.VolleyAdapter()
    adapter.reset(18, "play")
    session = practice.sessions[0]
    adapter.step(adapter.neutral_action())
    assert not session.actions
    adapter.step(adapter.clamp(dict(play=True, move=0, jump=0)))
    assert session.actions == [(0, 0)]
    adapter.state.update(tick=1200, score=4, rival=2, done=True, won=True)
    status = adapter.status()
    assert status["success"] and status["outcome"] == "AI won 4–2 vs Practice Bot"
    assert status["progress_label"] == "Practice Bot 2–4 AI (right)"
    adapter.state.update(tick=13500, score=2, rival=2, timeout=True, won=False)
    status = adapter.status()
    assert (
        status["done"] and not status["success"] and "Time limit" in status["outcome"]
    )
    assert status["seconds"] == 180
    adapter.stop()
    adapter.stop()
    assert session.closed


@pytest.mark.parametrize("stage", ["start", "step"])
def test_stop_interrupts_blocked_native_io(tmp_path, practice, stage):
    waiting = threading.Event()

    def launch(seed, *, cancel):
        def block(*args):
            waiting.set()
            deadline = time.monotonic() + 5
            while not cancel() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert cancel()
            raise RuntimeError("Session cancelled")

        if stage == "start":
            return block()
        session = Practice(seed, cancel=cancel)
        practice.sessions.append(session)
        session.step = block
        return session

    practice.driver.Session = launch
    manager = PlayManager(tmp_path, stop_timeout_s=2)
    packages.register_installed(manager, tmp_path)
    manager.start(POLICY, seed=17)
    assert waiting.wait(timeout=5)
    stopped = manager.stop()
    assert stopped["state"] == "stopped" and stopped["reason"] == "cancelled"
    assert "error" not in stopped and all(s.closed for s in practice.sessions)


def test_art_rejects_an_unverified_archive(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import volley_render

    monkeypatch.setenv("BOTMMO_BLOBBY_ART", str(tmp_path))
    (tmp_path / "backgrounds.zip").write_bytes(b"not game art")
    with pytest.raises(ValueError, match="Unverified"):
        volley_render.ready()


def test_renderer_follows_ball_and_players_without_game_files(monkeypatch):
    from bot_mmorpg.plugins.gameplay import volley_render

    def sprite(color):
        return Image.new("RGBA", (75, 89), color)

    background = Image.new("RGB", (800, 600), "#26354a")
    shadow = sprite((0, 0, 0, 0))
    blobs = [[sprite(c)] * 5 for c in volley_render.COLORS]
    ball = [sprite((0, 0, i)) for i in range(16)]
    data = background, ball, shadow, blobs, [[shadow] * 5] * 2
    monkeypatch.setattr(volley_render, "_root", lambda: None)
    monkeypatch.setattr(volley_render, "_art", lambda _root: data)
    raw = [0] * 24
    raw[1:3], raw[5:7], raw[9:11] = (120, 440), (610, 298), (450, 150)
    raw[21] = 3.2
    state = dict(raw=raw, side="right", opponent="Rival", points=3, done=False)
    first = volley_render.render(state)
    assert first.size == (800, 600) and first.mode == "RGB"
    assert first.getpixel((450, 150)) == (0, 0, 8)
    assert first.getpixel((120, 440)) == volley_render.COLORS[1]
    assert first.getpixel((610, 298)) == volley_render.COLORS[0]
    assert first.getpixel((96, 45)) == (255, 218, 82)
    raw[9], raw[15], raw[21] = 330, 1, 0
    second = volley_render.render(state)
    assert second.getpixel((450, 150)) == background.getpixel((450, 150))
    assert second.getpixel((330, 150)) == (0, 0, 0)
    assert second.getpixel((704, 45)) == (255, 218, 82)
