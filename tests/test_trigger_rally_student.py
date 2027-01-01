"""Neural driver checks on synthetic examples. No install or course access."""

import json
import math

import numpy as np
import pytest

from devtools.trigger_rally import student, teacher


def test_observation_is_local_and_controls_are_separate(monkeypatch):
    state = (0, 0, 1, 1, 0, 14, 0, 0.1, 1, 0)
    route = [(0, 0), (1, 0), (20, 20)]
    index, obs = teacher.features(route, 0, state)
    assert index == 0 and obs == (-math.pi / 4, 0.1, 0)
    assert teacher.action(route, 0, state) == (0, teacher.controls(obs))
    assert teacher.controls(obs, False) == (0, 0.24, 0)

    def simulate(route, goals, policy, frames):
        return policy(0, obs)

    monkeypatch.setattr(teacher, "drive", simulate)
    monkeypatch.setattr(teacher, "controls", lambda *_: pytest.fail("teacher leak"))
    model = student._model(student._init(1))
    assert student.rollout([], [], 0, "student", model) == student.runtime.predict(
        model, obs
    )


def test_disturbance_is_shared_but_label_stays_clean(monkeypatch):
    assert set(student.TRAIN).isdisjoint(student.CHECK)
    assert not any(student.disturbances(0))
    offsets = student.disturbances(101)
    assert offsets == student.disturbances(101) != student.disturbances(102)
    assert len(offsets) == teacher.LIMIT
    assert 0 < abs(offsets[30]) <= 0.18
    assert offsets[30:36] == [offsets[30]] * 6 and offsets[36] == 0

    def simulate(route, goals, policy, frames):
        return policy(30, (0, 0, 1))

    monkeypatch.setattr(teacher, "drive", simulate)
    rows = []
    result = student.rollout([], [], 101, "teacher", lessons=rows)
    assert result == (offsets[30], 1, 0) == rows[0][6:9]
    assert rows[0][3:6] == teacher.controls((0, 0, 1))
    with pytest.raises(ValueError):
        student.rollout([], [], student.CHECK[0], "teacher", lessons=[])


def test_adam_learns_and_exports_only_finite_weights(tmp_path):
    examples = np.zeros((32, 11))
    examples[:, 0] = np.linspace(-1, 1, 32)
    examples[:, 3] = examples[:, 0] * 0.37
    examples[:, 4] = 0.5

    def loss(model):
        predictions = np.array(
            [student.runtime.predict(model, row[:3]) for row in examples]
        )
        return np.mean((predictions - examples[:, 3:6]) ** 2)

    model = student.fit(examples)
    assert loss(model) < loss(student._model(student._init(42))) * 0.5
    dest = tmp_path / "model.json"
    student._save(dest, model)
    assert student.runtime.load_model(dest) == model
    with pytest.raises(FileExistsError):
        student._save(dest, {})
    examples[0, 0] = math.nan
    with pytest.raises(ValueError):
        student.fit(examples)


def test_all_failures_count_and_time_is_for_finishes_only():
    good = dict(
        times=[5, 10, 20, 25], seconds=25, offroad_s=1, adjusted_s=27.5, reset=False
    )
    timeout = dict(good, times=[], seconds=150, adjusted_s=152.5)
    reset = dict(good, times=[5], reset=True)
    slow = dict(good, adjusted_s=85.1)
    summary = student.summarize([good, timeout, reset, slow])
    assert (summary["finishes"], summary["passes"], summary["resets"]) == (2, 1, 1)
    assert summary["mean_adjusted_s"] == 56.3
    assert student.summarize([timeout])["mean_finish_s"] is None
    stats = {k: student.summarize([timeout] * 10) for k in student.DRIVERS}
    stats["teacher"] = student.summarize([good] * 10)
    stats["student"] = student.summarize([good] * 9 + [timeout])
    assert student.passed(stats)
    stats["heuristic"] = student.summarize([good] * 10)
    assert not student.passed(stats)
    stats["student"] = student.summarize([good] * 10)
    assert student.passed(stats)
    stats["random"] = student.summarize([good] * 3 + [timeout] * 7)
    assert not student.passed(stats)


def test_freeze_and_trace_refuse_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(student, "_evidence", lambda work: {})
    student._save(tmp_path / "model.json", student._model(student._init(1)))
    model_hash = student._sha(tmp_path / "model.json")
    student._save(
        tmp_path / "freeze.json",
        dict(
            model_sha256=model_hash, training=student.TRAIN, development=student.CHECK
        ),
    )
    assert student.verify(tmp_path)["model_sha256"] == model_hash
    student._save(tmp_path / "trace.json", {"version": 1})
    student._save(
        tmp_path / "report.json",
        dict(
            model_sha256=model_hash,
            freeze_sha256=student._sha(tmp_path / "freeze.json"),
            trace_sha256=student._sha(tmp_path / "trace.json"),
            seed=student.CHECK[0],
            passed=False,
            **{k: {"attempts": 0} for k in student.DRIVERS},
        ),
    )
    assert not student.benchmark(tmp_path)["passed"]
    (tmp_path / "trace.json").write_text(json.dumps({}))
    with pytest.raises(ValueError, match="trace"):
        student.trace(tmp_path)
    (tmp_path / "model.json").write_text("{}")
    with pytest.raises(ValueError, match="freeze"):
        student.verify(tmp_path)
