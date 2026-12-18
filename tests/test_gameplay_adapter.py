"""G04: offline gameplay adapter interface, safe control loop and event recorder."""

from __future__ import annotations

import json

import pytest

from bot_mmorpg.plugins.gameplay import (
    ActionSpec,
    AdapterError,
    ControlLoop,
    EventRecorder,
    GameAdapter,
    Observation,
)


class FakeKart(GameAdapter):
    game_id = "supertuxkart"

    def __init__(self, freeze_after=None, finish_after=5):
        super().__init__()
        self.frame, self.sent, self.stopped = 0, [], False
        self.freeze_after, self.finish_after = freeze_after, finish_after

    def reset(self, seed, challenge):
        self.frame = 0
        return Observation(0, 0.0, image="pixels", info={})

    def observe(self):
        if self.freeze_after is None or self.frame < self.freeze_after:
            self.frame += 1
        return Observation(self.frame, 0.0, image="pixels", info={})

    def allowed_actions(self):
        return [
            ActionSpec("steer"),
            ActionSpec("accel", 0.0, 1.0),
            ActionSpec("rescue", boolean=True),
        ]

    def step(self, action):
        self.sent.append(action)

    def status(self):
        return {
            "done": len(self.sent) >= self.finish_after,
            "progress": len(self.sent) / 10,
        }

    def evaluator_truth(self):
        return {"centre_line_error": 0.3}

    def stop(self):
        self.stopped = True


def test_only_allowlisted_offline_games():
    class Gta(FakeKart):
        game_id = "gta_v"

    with pytest.raises(AdapterError, match="allowlisted"):
        Gta()


def test_actions_are_clamped_and_unknown_ones_refused():
    k = FakeKart()
    assert k.clamp({"steer": 5, "accel": -3, "rescue": 1}) == {
        "steer": 1.0,
        "accel": 0.0,
        "rescue": 1.0,
    }
    with pytest.raises(AdapterError, match="not allowed"):
        k.clamp({"fire_missile": 1})
    with pytest.raises(AdapterError, match="finite"):
        k.clamp({"steer": float("nan")})


def test_loop_records_sources_releases_controls_and_hides_truth():
    k, rec = FakeKart(), EventRecorder()
    seen = []

    def policy(obs):
        seen.append(obs)
        return {"steer": 0.2, "accel": 1.0}

    out = ControlLoop(k, policy, "policy", rec).run(seed=3, challenge="lap")
    assert out["reason"] == "done" and k.stopped
    assert k.sent[-1] == {"steer": 0.0, "accel": 0.0, "rescue": 0.0}  # released
    assert [e["seq"] for e in rec.events] == list(range(len(rec.events)))  # monotonic
    assert {e["source"] for e in rec.events if e["kind"] == "action"} == {"policy"}
    assert all("centre_line_error" not in o.info for o in seen)  # truth never shown
    assert out["truth"] == {"centre_line_error": 0.3}  # evaluator gets it


def test_stale_pictures_and_bad_actions_stop_safely(tmp_path):
    k = FakeKart(freeze_after=2, finish_after=999)
    rec = EventRecorder(tmp_path / "events.jsonl")
    out = ControlLoop(k, lambda o: {"steer": 0.0}, "baseline", rec, max_stale=5).run(
        1, "lap"
    )
    rec.close()
    assert out["reason"] == "stale_observation" and k.stopped
    kinds = [
        json.loads(line)["kind"]
        for line in (tmp_path / "events.jsonl").read_text().splitlines()
    ]
    assert kinds[0] == "reset" and kinds[-2:] == ["release", "stop"]

    k2 = FakeKart(finish_after=999)
    out2 = ControlLoop(k2, lambda o: {"nitro": 1}, "policy", EventRecorder()).run(
        1, "lap"
    )
    assert out2["reason"].startswith("refused") and k2.stopped


def test_slow_decisions_and_unknown_sources_are_rejected():
    import time

    k = FakeKart(finish_after=999)

    def slow(obs):
        time.sleep(0.05)
        return {"steer": 0.0}

    out = ControlLoop(k, slow, "policy", EventRecorder(), max_decision_s=0.01).run(
        1, "lap"
    )
    assert out["reason"] == "decision_too_slow" and k.stopped
    with pytest.raises(AdapterError, match="source"):
        ControlLoop(FakeKart(), slow, "llm_freestyle", EventRecorder())
