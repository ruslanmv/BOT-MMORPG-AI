"""Private simulator API checks. Native integration runs only by explicit opt-in."""

import os
import subprocess

import pytest

from devtools.trigger_rally import app_check as app


def test_research_policy_only_takes_unperturbed_play(monkeypatch):
    sim = app.WarmUp()
    monkeypatch.setattr(app.student, "road", lambda: pytest.fail("unexpected course"))
    for args in [(801, "play"), (0, "unknown")]:
        with pytest.raises(app.AdapterError):
            sim.reset(*args)
    assert sim.clamp({"turn": -5, "gas": 2, "brake": -1}) == {
        "turn": -1,
        "gas": 1,
        "brake": 0,
    }
    assert sim.game_id == "research_sim"
    sim.stop()
    assert sim.closed


def test_bad_archive_never_launches(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "require_dev", lambda: None)
    monkeypatch.setattr(app.student, "WORK", tmp_path.resolve())
    (tmp_path / "report.json").write_text('{"passed":true}')
    monkeypatch.setattr(
        app.student, "trace", lambda *_: pytest.fail("unverified report")
    )
    with pytest.raises(ValueError, match="Restore"):
        app.verify_play()


def test_frozen_driver_uses_feedback_and_closes_without_extra_step(monkeypatch):
    from io import BytesIO

    class Process:
        def __init__(self):
            self.stdin = BytesIO()
            self.stdout = BytesIO()
            self.waited = False

        def wait(self, timeout):
            self.waited = True
            return 0

    proc = Process()
    monkeypatch.setattr(
        app.student,
        "road",
        lambda: ([(0, 0), (50, 0)], [(50, 0), (100, 0), (150, 0), (200, 0)]),
    )
    model = app.student._model(app.student._init(4))
    monkeypatch.setattr(app, "_verified_model", lambda: model)
    monkeypatch.setattr(app.subprocess, "Popen", lambda *_args, **_kwargs: proc)
    states = iter(
        [
            (0, 0, 1, 1, 0, 0, 0, 0, 1, 0),
            (50, 0, 1, 1, 0, 14, 0, 0.2, 0, 0),
            (100, 0, 1, 1, 0, 15, 0, -0.1, 1, 0),
        ]
    )
    monkeypatch.setattr(app, "_read", lambda _: next(states))
    sim = app.WarmUp()
    obs = sim.reset(0, "play")
    for _ in range(2):
        expected = app.student.runtime.predict(model, obs.info["features"])
        sim.step(sim.clamp(sim.decide(obs)))
        assert (
            tuple(map(float, proc.stdin.getvalue().splitlines()[-1].split()))
            == expected
        )
        obs = sim.observe()
    sim.step(sim.neutral_action())
    sim.stop()
    assert sim.closed and proc.waited and proc.stdin.closed and proc.stdout.closed
    assert sim.status()["times"] == [0.1, 0.2]
    assert sim.status()["adjusted_s"] == 0.45
    assert sim.status()["steps"] == 2


def test_stalled_release_kills_process_and_refuses_success():
    from io import BytesIO

    class Process:
        def __init__(self):
            self.stdin = BytesIO()
            self.stdout = BytesIO()
            self.killed = False

        def wait(self, timeout=None):
            if not self.killed:
                raise subprocess.TimeoutExpired("drive", timeout)
            return -9

        def kill(self):
            self.killed = True

    sim = app.WarmUp()
    sim.process = Process()
    with pytest.raises(app.AdapterError, match="exit"):
        sim.stop()
    assert sim.process.killed and not sim.status()["closed"]


@pytest.mark.skipif(
    os.environ.get("TEST_TRIGGER_RALLY_PSIM") != "1",
    reason="requires pinned local Warm Up evidence",
)
def test_private_native_api():
    report = app.verify_play()
    assert report["verdict"] == "PASS"
    assert report["demo"]["success"] and report["demo"]["closed"]
    assert report["stop"] == "stopped"
    assert 0 < report["cancelled_after_steps"] < report["demo"]["steps"]
    assert (report["unauthenticated"], report["online"]) == (401, 409)
