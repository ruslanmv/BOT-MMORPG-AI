"""Play mode (G07) backend: allowlist, online refusal, Stop, watchdog, one run at a time."""

import threading
import time

import pytest

from bot_mmorpg.plugins.gameplay import adapter as gp
from bot_mmorpg.plugins.gameplay.play import PlayError, PlayManager, PlayPolicy


class FakeGame(gp.GameAdapter):
    game_id = "research_sim"

    def __init__(self, steps=10_000, step_delay=0.0, block=None):
        super().__init__()
        self.steps, self.delay, self.block = steps, step_delay, block
        self.frame, self.actions, self.stopped = 0, [], False

    def reset(self, seed, challenge):
        self.frame = 0
        return self.observe()

    def observe(self):
        return gp.Observation(self.frame, time.monotonic(), None, {})

    def allowed_actions(self):
        return [gp.ActionSpec("steer", -1, 1)]

    def step(self, action):
        if self.block is not None:
            self.block.wait(30)
        self.actions.append(action)
        self.frame += 1
        time.sleep(self.delay)

    def status(self):
        return {"done": self.frame >= self.steps, "frame": self.frame}

    def stop(self):
        self.stopped = True


def entry(game, policy=None, **kw):
    return PlayPolicy(policy_id="fake", game_id="research_sim", title="Fake", source="policy",
                      evidence="tests", adapter_factory=lambda: game,
                      policy_factory=lambda ad: policy or (lambda obs: {"steer": 0.5}), **kw)  # fmt: skip


def wait(m, states, t=10):
    end = time.time() + t
    while time.time() < end and m.status()["state"] not in states:
        time.sleep(0.02)
    return m.status()


def test_only_allowlisted_games_and_passed_policies_can_register(tmp_path):
    m = PlayManager(tmp_path)
    bad = entry(FakeGame())
    bad.game_id = "gta_v"
    with pytest.raises(PlayError):
        m.register(bad)
    baseline = entry(FakeGame())
    baseline.source = "baseline"
    with pytest.raises(PlayError):
        m.register(baseline)
    no_proof = entry(FakeGame())
    no_proof.evidence = ""
    with pytest.raises(PlayError):
        m.register(no_proof)


def test_online_play_and_unknown_policies_are_refused(tmp_path):
    m = PlayManager(tmp_path)
    m.register(entry(FakeGame()))
    with pytest.raises(PlayError, match="online"):
        m.start("fake", online=True)
    with pytest.raises(PlayError, match="unknown"):
        m.start("nope")
    assert m.status() == {"state": "idle"}


def test_a_run_finishes_and_releases_the_controls(tmp_path):
    g = FakeGame(steps=20)
    m = PlayManager(tmp_path)
    m.register(entry(g))
    m.start("fake", seed=3)
    st = wait(m, ("finished", "error"))
    assert st["state"] == "finished" and st["reason"] == "done" and g.stopped
    assert g.actions[-1] == {"steer": 0.0}  # neutral: controls released
    assert list((tmp_path / "play").glob("fake-*.jsonl"))  # every step recorded


def test_stop_cancels_a_running_game_and_one_run_at_a_time(tmp_path):
    g = FakeGame(step_delay=0.01)
    m = PlayManager(tmp_path)
    m.register(entry(g, max_steps=100_000))
    m.start("fake")
    wait(m, ("running",))
    with pytest.raises(PlayError, match="already"):
        m.start("fake")
    st = m.stop()
    assert st["state"] == "stopped" and st["reason"] == "cancelled"
    assert g.stopped and g.actions[-1] == {"steer": 0.0}


def test_stop_releases_controls_even_when_the_game_hangs(tmp_path):
    block = threading.Event()
    g = FakeGame(block=block)
    m = PlayManager(tmp_path, stop_timeout_s=0.3)
    m.register(entry(g))
    m.start("fake")
    time.sleep(0.2)
    st = m.stop()
    assert st["state"] == "stopped" and "released" in st["error"] and g.stopped
    block.set()


def test_watchdog_stops_a_slow_policy(tmp_path):
    def slow(obs):
        time.sleep(0.2)
        return {"steer": 1.0}

    g = FakeGame()
    m = PlayManager(tmp_path)
    m.register(entry(g, policy=slow, max_decision_s=0.05))
    m.start("fake")
    st = wait(m, ("finished", "error", "stopped"))
    assert st["reason"] == "decision_too_slow" and g.stopped


def test_routes_need_a_token_to_control_a_game(tmp_path):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay.api import make_play_router

    m = PlayManager(tmp_path)
    m.register(entry(FakeGame(steps=5)))
    app = FastAPI()
    app.include_router(make_play_router(expected_token="t", manager=m))
    c = TestClient(app)
    assert c.post("/play/start", json={"policy_id": "fake"}).status_code == 401
    assert c.post("/play/start", json={"policy_id": "fake", "online": True},
                  headers={"x-auth-token": "t"}).status_code == 409  # fmt: skip
    assert (
        c.get("/play/policies", headers={"x-auth-token": "t"}).json()["policies"][0][
            "game_id"
        ]
        == "research_sim"
    )
    r = c.post("/play/start", json={"policy_id": "fake"}, headers={"x-auth-token": "t"})
    assert r.status_code == 200
    # no token configured: reading may work in development, controlling never does
    open_app = FastAPI()
    open_app.include_router(
        make_play_router(expected_token=None, manager=PlayManager(tmp_path / "o"))
    )
    assert TestClient(open_app).post("/play/stop").status_code == 401
