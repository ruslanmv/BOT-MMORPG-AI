"""Vision-teacher labels for visual learning, in the research simulator first.

The teacher labels a bounded sample of *training* frames; validation and the
held-out test keep genuine (simulator-state) labels, so the evaluation gate
still measures real performance. No network: a fake teacher reads the PNG the
runner sends and answers from the pixels.
"""

from __future__ import annotations

import base64
import json
import struct
import zlib

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import export as ex
from bot_mmorpg.plugins.ai_training import runner as rn
from bot_mmorpg.plugins.ai_training.advisor import propose_plan
from bot_mmorpg.plugins.ai_training.gateway import (
    BudgetExceeded,
    GatewayError,
    PreflightResult,
    png_bytes,
)
from bot_mmorpg.plugins.ai_training.schemas import AutoTeachPlan, PlanValidationError
from bot_mmorpg.plugins.platform_bridge.simulator import AGENT_RGB, GOAL_RGB

SEL = {
    "game_id": "autoteach_courier",
    "platform_id": "research_sim",
    "connector_id": "research_simulator",
    "mode": "visual_only",
    "task_id": "scene_recognition",
    "teacher_route": "ollabridge_local",
    "teacher_model": "llava",
    "max_teacher_requests": 60,
    "effort": "quick",
    "label_source": "teacher",
}


def decode_png(data: bytes) -> np.ndarray:
    """Decoder for gateway.png_bytes output (RGB8, filter 0 rows)."""
    pos, idat, w, h = 8, b"", 0, 0
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos : pos + 4])
        tag, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + n]
        if tag == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    rows = [raw[r * (3 * w + 1) + 1 : (r + 1) * (3 * w + 1)] for r in range(h)]
    return np.frombuffer(b"".join(rows), np.uint8).reshape(h, w, 3)


class FakeTeacher:
    """Answers like a vision model: finds the blue player and green goal."""

    def __init__(self, budget=60, wrong_every=0, fail_every=0, garbage_every=0):
        self.budget, self.requests_used = budget, 0
        self.wrong_every, self.fail_every, self.garbage_every = (
            wrong_every,
            fail_every,
            garbage_every,
        )
        self.audit, self.images = [], 0

    def preflight(self):
        return PreflightResult(
            ok=True, route="local", model="llava", image_input="verified"
        )

    def image_message(self, prompt, image):
        uri = "data:image/png;base64," + base64.b64encode(png_bytes(image)).decode()
        return [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": uri}},
                ],
            }
        ]

    def chat(self, messages, max_tokens=200):
        if self.requests_used >= self.budget:
            raise BudgetExceeded()
        self.requests_used += 1
        self.audit.append({"served_model": "fake-vision"})
        content = messages[0]["content"]
        if isinstance(content, str):  # gateway_advice: text only
            return "{}"
        self.images += 1
        k = self.images
        if self.fail_every and k % self.fail_every == 0:
            raise GatewayError("provider_unavailable", "flaky provider")
        if self.garbage_every and k % self.garbage_every == 0:
            return "I am not sure."
        img = decode_png(
            base64.b64decode(content[1]["image_url"]["url"].split(",", 1)[1])
        )
        a = np.argwhere(np.all(img == AGENT_RGB, axis=-1)).mean(axis=0)
        g = np.argwhere(np.all(img == GOAL_RGB, axis=-1)).mean(axis=0)
        dr, dc = g - a
        lab = (
            ("goal_up" if dr < 0 else "goal_down")
            if abs(dr) >= abs(dc)
            else ("goal_left" if dc < 0 else "goal_right")
        )
        if self.wrong_every and k % self.wrong_every == 0:
            lab = {
                "goal_up": "goal_down",
                "goal_down": "goal_up",
                "goal_left": "goal_right",
                "goal_right": "goal_left",
            }[lab]
        return json.dumps({"label": lab})


def plan(**over):
    p = propose_plan(SEL, hardware={"cuda": False})
    p.epochs = 2
    p.max_storage_mb = 48
    p.eval_episodes = 5
    p.min_improvement = 0.0
    for k, v in over.items():
        setattr(p, k, v)
    return p.validate()


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch):
    monkeypatch.setattr(rn, "TEACHER_BACKOFF_S", 0.0)


@pytest.fixture
def accept_gate(monkeypatch):
    seen = []

    def gate(candidate, baseline, min_improvement, previous=None):
        seen.append(candidate)
        return {"accepted": True, "reasons": [], "note": "test override"}

    monkeypatch.setattr(rn.ev, "gate", gate)
    return seen


def run(tmp_path, teacher, p):
    m = rn.AutoTeachManager(tmp_path, gateway_factory=lambda _p: teacher)
    with ex.deny_network():
        return m.start(p.to_dict(), p.plan_hash, run_async=False)


def test_teacher_labels_train_the_student_and_genuine_labels_score_it(
    tmp_path, accept_gate
):
    teacher = FakeTeacher(budget=60, wrong_every=10)  # 1 in 10 labels wrong on purpose
    rec = run(tmp_path, teacher, plan())
    assert rec.state == "review_ready", (rec.reason, rec.artifacts.get("error_trace"))
    rep = rec.metrics["teacher_labels"]
    assert rep["provenance"] == "teacher_inferred" and rep["served_models"] == [
        "fake-vision"
    ]
    assert rep["labeled"] >= 40 and rep["requests_used"] <= 60
    assert 0.8 <= rep["agreement_with_genuine"] <= 0.95  # information only
    assert rep["by_served_model"]["fake-vision"]["labeled"] == rep["labeled"]
    trial = rec.metrics["trials"][0]
    assert trial["train_frames"] == rep["labeled"]  # trained on teacher labels only
    test = rec.metrics["test"]  # held-out test episodes, genuine labels
    assert test["candidate"]["episodes"] >= 1 and "baseline_majority" in test
    audit = json.loads(
        (tmp_path / "premium" / "runs" / rec.job_id / "teacher_labels.json").read_text()
    )
    assert (
        audit["report"]["labeled"] == rep["labeled"]
        and len(audit["labels"]) == rep["asked"]
    )


def test_teacher_failures_and_unusable_answers_are_skipped_never_guessed(
    tmp_path, accept_gate
):
    teacher = FakeTeacher(budget=60, fail_every=7, garbage_every=5)
    rec = run(tmp_path, teacher, plan())
    assert rec.state == "review_ready", rec.reason
    rep = rec.metrics["teacher_labels"]
    assert rep["failed_requests"] >= 5 and rep["unusable_answers"] >= 8
    assert (
        rep["labeled"]
        == rep["asked"] - rep["failed_requests"] - rep["unusable_answers"]
    )
    assert rep["agreement_with_genuine"] == 1.0  # only real answers were used


def test_too_few_teacher_labels_blocks_the_run(tmp_path):
    rec = run(tmp_path, FakeTeacher(budget=5), plan(max_teacher_requests=5))
    assert rec.state == "blocked" and "labeled only" in rec.reason


def test_a_dead_teacher_stops_after_consecutive_failures(tmp_path):
    teacher = FakeTeacher(budget=60, fail_every=1)
    rec = run(tmp_path, teacher, plan())
    assert rec.state == "blocked"
    assert (
        teacher.images == rn.TEACHER_MAX_CONSECUTIVE_FAILURES
    )  # stopped, did not burn the budget


def test_teacher_labels_plan_rules_and_unchanged_hashes():
    with pytest.raises(PlanValidationError, match="dataset collected for labeling"):
        plan(platform_id="steam_pc", connector_id="steam_window").validate()
    base = dict(
        plan().to_dict(), teacher_route="none", teacher_model="", max_teacher_requests=0
    )
    with pytest.raises(PlanValidationError, match="OllaBridge teacher"):
        AutoTeachPlan.from_dict(base).validate()
    with pytest.raises(PlanValidationError, match="label_source"):
        AutoTeachPlan.from_dict(dict(plan().to_dict(), label_source="magic")).validate()
    # A plan that does not use teacher labels hashes exactly as before the field existed.
    p = plan(label_source="genuine")
    assert "label_source" not in p.canonical()
    assert plan().plan_hash != p.plan_hash  # the choice is part of what is approved


def test_backoff_grows_with_consecutive_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(rn, "TEACHER_BACKOFF_S", 0.05)
    teacher = FakeTeacher(budget=60, fail_every=1)
    import time as _t

    t0 = _t.monotonic()
    rec = run(tmp_path, teacher, plan())
    waited = _t.monotonic() - t0
    assert rec.state == "blocked"
    assert (
        waited >= 0.05 * (1 + 2 + 3 + 4) * 0.9
    )  # paused 1x, 2x, 3x, 4x before giving up
