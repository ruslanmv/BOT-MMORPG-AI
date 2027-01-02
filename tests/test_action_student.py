"""Small action learners and private app registration, without game assets."""

import hashlib
import json

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import (
    crafter_policy,
    crafter_student as cs,
    local_student,
)
from bot_mmorpg.plugins.gameplay.action_ranker import ActionRanker
from bot_mmorpg.plugins.gameplay.play import PlayManager
from devtools.play import ranker


def test_weights_follow_lessons_and_reject_wrong_action_and_feature_order():
    # A two-button task unrelated to Crafter. Reversing lessons must reverse predictions.
    x = np.array([[[1], [0]], [[0], [1]]])
    actions = ("turn", "brake")
    columns = ("distance",)
    for labels in ([0, 1], [1, 0]):
        ckpt = json.loads(json.dumps(ranker.fit(x, labels, actions, columns)))
        model = ActionRanker(ckpt, actions=actions, features=columns)
        assert [model.predict(row) for row in x] == labels
        with pytest.raises(ValueError):
            ActionRanker(ckpt, actions=actions[::-1], features=columns)
        with pytest.raises(ValueError):
            ActionRanker(ckpt, actions=actions, features=["wind"])
        with pytest.raises(ValueError):
            model.predict([[np.nan], [1]])
    for labels in ([0, 0], [-1, 1], [0, 2]):
        with pytest.raises(ValueError):
            ranker.fit(x, labels, actions, columns)


def example():
    return dict(
        schema="crafter-student.v1",
        terrain=dict(
            schema=crafter_policy.SCHEMA,
            classes=list(crafter_policy.CLASSES),
            coef=[[0, 1, 0]] * 21,
        ),
        ranker=dict(
            schema="action-ranker.v1",
            features=list(cs.FEATURES),
            actions=list(cs.ACTIONS),
            weights=[0.0] * len(cs.FEATURES),
        ),
    )


def test_changes_in_weights_control_every_decision_without_teacher(monkeypatch):
    def forbidden(*args):
        pytest.fail("teacher called at inference")

    monkeypatch.setattr(crafter_policy.Policy, "_plan", forbidden)
    monkeypatch.setattr(crafter_policy.Policy, "act", forbidden)
    monkeypatch.setattr(crafter_policy, "recipe", forbidden)
    image = np.full((64, 64, 3), 127, np.uint8)
    for i, name in enumerate(cs.ACTIONS):
        ckpt = example()
        key = name if i < 4 else name + ".bias"
        ckpt["ranker"]["weights"][cs.FEATURES.index(key)] = 1.0
        student = cs.Student(ckpt)
        assert student.act(image, {"inventory": {"wood": 3}}) == cs.CODES[i]
    ckpt["ranker"]["weights"][0] = float("nan")
    with pytest.raises(ValueError):
        cs.Student(ckpt)


def test_wood_spend_requires_feedback_and_memory_resets():
    enc = cs.Encoder(example()["terrain"])
    img = np.ones((64, 64, 3), np.uint8)
    col = cs.FEATURES.index("craft_pickaxe.wood_spent")
    for wood, expected in [(3, 0), (3, 0), (1, 2)]:
        assert enc.encode(img, {"wood": wood})[6, col] == expected
        enc.advance(5)
    enc.advance(1)
    assert enc.pos != cs.Encoder(example()["terrain"]).pos
    with pytest.raises(ValueError, match="pre-action"):
        enc.encode(img, {"wood": 0, "target": 2})


def test_only_pinned_local_pair_registers_and_rechecks_at_play(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages

    monkeypatch.setattr(packages, "_crafter_ready", lambda: (True, ""))
    folder = tmp_path / local_student.FOLDER
    folder.mkdir(parents=True)
    manager = PlayManager(tmp_path)
    local_student.register(manager, tmp_path)
    assert manager.policies() == []
    raw = json.dumps(example()).encode()
    model = folder / "student.json"
    model.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    report = json.dumps({"hashes": {"student": digest}, "verdict": "PASS"}).encode()
    (folder / "summary.json").write_bytes(report)
    local_student.register(manager, tmp_path)
    assert not manager.policies()
    monkeypatch.setattr(local_student, "MODEL", digest)
    monkeypatch.setattr(local_student, "REPORT", hashlib.sha256(report).hexdigest())
    local_student.register(manager, tmp_path)
    assert manager.policies()[0]["source"] == "policy"
    model.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="changed"):
        manager._policies[local_student.ID].policy_factory(None)


def test_stop_during_world_generation_sends_no_actions_and_allows_restart(
    monkeypatch, tmp_path
):
    import threading
    from bot_mmorpg.plugins.gameplay.play import PlayPolicy

    started = threading.Event()
    release = threading.Event()
    adapter = local_student.PreviewAdapter
    monkeypatch.setattr(adapter, "_pending", None)

    def wait_for_map(future):
        started.set()
        release.wait(5)
        future.set_exception(ValueError("no map in this test"))

    monkeypatch.setattr(adapter, "_load", staticmethod(wait_for_map))
    manager = PlayManager(tmp_path, stop_timeout_s=1)
    manager.register(
        PlayPolicy(
            "preview",
            "crafter",
            "Test",
            "policy",
            "fixture",
            adapter,
            lambda _: lambda obs: pytest.fail("acted after cancellation"),
        )
    )
    try:
        for _ in range(2):
            manager.start("preview", 18501)
            assert started.wait(1)
            result = manager.stop()
            assert result["reason"] == "cancelled" and "error" not in result
            assert result["game"]["steps"] == 0
    finally:
        release.set()


def test_staging_refuses_substitute_data_and_never_overwrites(tmp_path, monkeypatch):
    from devtools.play import student_factory as factory

    with pytest.raises(ValueError):
        factory.stage(tmp_path, tmp_path)
    assert not (tmp_path / local_student.FOLDER).exists()
    monkeypatch.setattr(factory, "verify", lambda *a: {})
    (tmp_path / "student.json").write_text("1")
    (tmp_path / "summary.json").write_text("2")
    with pytest.raises(ValueError):
        factory.stage(tmp_path, tmp_path)
    dest = tmp_path / local_student.FOLDER
    dest.mkdir()
    (dest / "student.json").write_text("my own work")
    with pytest.raises(ValueError):
        factory.stage(tmp_path, tmp_path)
    assert (dest / "student.json").read_text() == "my own work"
