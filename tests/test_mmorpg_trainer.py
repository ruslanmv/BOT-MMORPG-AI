"""MMORPG trainer: many actions at once plus the mouse, honest test split, gate against a train-split baseline."""

from __future__ import annotations

import json

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import mmorpg_trainer as mt  # noqa: E402
from bot_mmorpg.plugins.ai_training.dataset import DatasetWriter, load_manifest  # noqa: E402

ACTIONS = ["move_forward", "skill_1", "target_nearest", "idle"]


def _make_dataset(root, episodes=5, n=60, learnable=True, seed=0):
    """Frames show which actions are held: red channel on = move_forward, green channel on = skill_1."""
    rng = np.random.default_rng(seed)
    w = DatasetWriter(root, "play", purpose="test", game_id="g", platform_id="p",
                      label_classes=["a", "b"], source="test")  # fmt: skip
    for e in range(episodes):
        acts = np.zeros((n, len(ACTIONS)), dtype=np.uint8)
        acts[:, 0] = rng.integers(0, 2, n)
        acts[:, 1] = rng.integers(0, 2, n)
        acts[:, 3] = (acts[:, :3].sum(1) == 0).astype(np.uint8)
        frames = np.zeros((n, 64, 64, 3), dtype=np.uint8)
        src = acts if learnable else rng.integers(0, 2, (n, len(ACTIONS)))
        frames[src[:, 0] == 1, :, :, 0] = 255
        frames[src[:, 1] == 1, :, :, 1] = 255
        mouse = np.full((n, 10), 0.5, dtype=np.float32)
        mouse[:, 0] = acts[:, 0] * 0.8 + 0.1  # x follows move_forward
        ep = f"rec{e}"
        entry = w.add_episode(ep, frames, np.zeros(n, dtype=np.int64), provenance="human_recorded",
                              label_mask=np.ones(n, dtype=bool),
                              meta={"actions_file": f"episodes/{ep}.actions.npz",
                                    "mouse_file": f"episodes/{ep}.mouse.npz"})  # fmt: skip
        assert entry
        np.savez_compressed(w.dir / "episodes" / f"{ep}.actions.npz", actions=acts)
        np.savez_compressed(w.dir / "episodes" / f"{ep}.mouse.npz", mouse=mouse)
    w.manifest["mmorpg_actions"] = {"space": "test", "actions": ACTIONS}
    w.save()


def test_trainer_learns_simultaneous_actions_and_beats_the_baseline(tmp_path):
    _make_dataset(tmp_path)
    res = mt.train(tmp_path, "play", architecture="mobilenet_v3", epochs=12, batch_size=16,
                   learning_rate=3e-3, device="cpu")  # fmt: skip
    test = res["test"]["actions"]
    assert set(res["split"]) == {"train", "val", "test"} and all(res["split"].values())
    assert not set(res["split"]["test"]) & set(
        res["split"]["train"]
    )  # an episode never crosses splits
    assert res["gate"]["accepted"], res["gate"]
    assert test["micro_f1"] > res["baseline_test"]["actions"]["micro_f1"]
    assert res["test"]["mouse"]["mae_xy"] <= res["baseline_test"]["mouse"]["mae_xy"]
    man = mt.export_candidate(
        res, tmp_path, "play", "g", tmp_path / "bundle", register_root=tmp_path / "hub"
    )
    assert man["status"] == "testing" and man["heads"]["mouse"] == [4, 14]
    assert not (tmp_path / "hub" / "active_model.json").exists()  # never activated
    from bot_mmorpg.plugins.ai_training.export import load_bundle

    model, loaded = load_bundle(tmp_path / "bundle")  # weights_only load, hash checked
    assert loaded["label_schema"]["classes"][:4] == ACTIONS


def test_gate_rejects_a_model_that_only_matches_the_baseline():
    base = {"micro_f1": 0.5, "macro_f1": 0.4}
    assert not mt.mmorpg_gate({"micro_f1": 0.5, "macro_f1": 0.6}, base)["accepted"]
    assert mt.mmorpg_gate({"micro_f1": 0.6, "macro_f1": 0.5}, base)["accepted"]


def test_scores_count_only_actions_that_occur_and_baseline_uses_train_only():
    truth = np.array([[1, 0, 0], [1, 1, 0], [0, 0, 0]], dtype=np.uint8)
    pred = np.array([[1, 0, 0], [1, 0, 0], [0, 0, 1]], dtype=np.uint8)
    s = mt.f1_scores(truth, pred, ["a", "b", "c"])
    assert set(s["per_action_f1"]) == {"a", "b"} and s["per_action_f1"]["a"] == 1.0
    tr = mt.MmorpgArrays(np.zeros((4, 2, 2, 3), np.uint8), np.array([[1, 0], [1, 0], [1, 1], [0, 0]], np.uint8),
                         np.full((4, 10), 0.25, np.float32), ["x"])  # fmt: skip
    on, mouse_mean = mt.baseline(tr)
    assert on.tolist() == [1, 0] and float(mouse_mean[0]) == 0.25


def test_trainer_refuses_datasets_without_mmorpg_labels_or_with_too_few_recordings(
    tmp_path,
):
    w = DatasetWriter(
        tmp_path,
        "plain",
        purpose="t",
        game_id="g",
        platform_id="p",
        label_classes=["a"],
        source="t",
    )
    w.add_episode(
        "e0",
        np.zeros((2, 8, 8, 3), np.uint8),
        np.zeros(2, np.int64),
        provenance="human_recorded",
    )
    with pytest.raises(mt.TrainerError):
        mt.train(tmp_path, "plain", epochs=1, device="cpu")
    _make_dataset(tmp_path / "two", episodes=2, n=8)
    with pytest.raises(mt.TrainerError, match="3 episodes"):
        mt.train(tmp_path / "two", "play", epochs=1, device="cpu")
    assert (
        json.loads(json.dumps(load_manifest(tmp_path / "two", "play")))[
            "mmorpg_actions"
        ]["actions"]
        == ACTIONS
    )
