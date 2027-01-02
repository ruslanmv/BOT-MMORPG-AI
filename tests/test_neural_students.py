"""No trial worlds or game installs required."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay.neural_ranker import SCHEMA, WIDTH, NeuralRanker
from devtools.play import neural_fit, neural_students as run

ACTIONS = ("left", "right")
COLUMNS = ("open", "near")


def tiny():
    return dict(
        schema=SCHEMA,
        actions=list(ACTIONS),
        features=list(COLUMNS),
        hidden=[[1.0] * WIDTH, [-1.0] * WIDTH],
        bias=[0.0] * WIDTH,
        output=[1.0] * WIDTH,
    )


def load(model):
    return NeuralRanker(model, actions=ACTIONS, features=COLUMNS)


def test_weighted_inference_and_reload():
    data = tiny()
    x = np.eye(2)
    assert load(json.loads(json.dumps(data))).predict(x) == 0
    data["output"] = [-1.0] * WIDTH
    assert load(data).predict(x) == 1
    for bad in (x[:1], [[1, np.nan], [0, 2]]):
        with pytest.raises(ValueError):
            load(data).predict(bad)


@pytest.mark.parametrize(
    "key,value",
    [
        ("schema", "action-ranker.v1"),
        ("actions", list(reversed(ACTIONS))),
        ("features", ["near", "open"]),
        ("hidden", []),
        ("bias", [1] * 31),
        ("output", [True] * 32),
        ("output", [float("nan")] * 32),
        ("output", ["1"] * 32),
        ("entrypoint", "teacher.py"),
    ],
)
def test_network_loader_rejects_unknown_or_malformed(key, value):
    with pytest.raises(ValueError):
        load({**tiny(), key: value})


def test_loss_gradients_by_finite_differences():
    rng = np.random.default_rng(42)
    x = rng.normal(size=(5, 3, 2))
    labels = np.array([0, 2, 1, 1, 0])
    params = [rng.normal(size=s) for s in ((2, 4), 4, 4)]

    def loss():
        logits = np.tanh(x @ params[0] + params[1]) @ params[2]
        return np.mean(
            np.logaddexp.reduce(logits, axis=1) - logits[np.arange(len(x)), labels]
        )

    for param, grad in zip(params, neural_fit.gradients(x, labels, params)):
        for idx in np.ndindex(param.shape):
            a = param[idx]
            param[idx] = a + 1e-5
            above = loss()
            param[idx] = a - 1e-5
            below = loss()
            param[idx] = a
            assert np.isclose(grad[idx], (above - below) / 2e-5, atol=1e-7)


def test_bad_training_data_and_plan_fail_before_any_fit(tmp_path):
    for labels in ([0, 0], [1, 1], [0.2, 0.8], [-1, 0], [0, 1, 0]):
        with pytest.raises(ValueError):
            neural_fit.fit(np.zeros((2, 2, 2)), labels, ACTIONS, COLUMNS)
    with pytest.raises(ValueError, match="approve"):
        run.train("crafter", tmp_path / "test", "wrong")
    with pytest.raises(FileExistsError):
        run.write_once(Path(__file__), {})


def fake(game, wins):
    def make(seed, i):
        if game == "crafter":
            return {
                r: dict(seed=seed, player=r, steps=6, dead=False, success=i < n)
                for r, n in wins.items()
            }
        return {r: dict(seed=seed, steps=7, success=i < n) for r, n in wins.items()}

    return {
        name: [make(seed, i) for i, seed in enumerate(seeds)]
        for name, seeds in run.CHECK[game].items()
    }


@pytest.mark.parametrize(
    "student,teacher,blind,expected",
    [
        (16, 18, 14, "PASS"),
        (15, 17, 13, "FAIL"),
        (16, 19, 14, "FAIL"),
        (19, 20, 18, "FAIL"),
    ],
)
def test_fixed_crafter_rule(student, teacher, blind, expected):
    data = fake("crafter", dict(student=student, hybrid=teacher, blind=blind, random=0))
    result = run.summarize("crafter", data, True)
    assert result["verdict"] == expected
    assert (
        result["scores"]["pickaxe"]["student"]["mean_capped_steps"]
        == (student * 6 + (20 - student) * 300) / 20
    )
    data["pickaxe"][0]["student"]["dead"] = True
    with pytest.raises(ValueError):
        run.summarize("crafter", data, True)


def test_minigrid_must_pass_both_sizes_and_no_world_may_be_replaced():
    data = fake("minigrid", dict(student=32, teacher=40, random=24))
    assert run.summarize("minigrid", data, True)["verdict"] == "PASS"
    for role, idx in (("student", 31), ("random", 24)):
        changed = copy.deepcopy(data)
        changed["16"][idx][role]["success"] = role == "random"
        assert run.summarize("minigrid", changed, True)["verdict"] == "FAIL"
    for change in (
        lambda d: d.pop("8"),
        lambda d: d["16"].pop(),
        lambda d: d["8"][1].update(d["8"][0]),
    ):
        changed = copy.deepcopy(data)
        change(changed)
        with pytest.raises(ValueError):
            run.summarize("minigrid", changed, True)


def test_resume_only_matching_pairs_and_do_not_repeat_a_finished_check(
    tmp_path, monkeypatch
):
    stamp = {"weights_sha256": "example", "plan_sha256": "test"}
    monkeypatch.setattr(run, "fingerprints", lambda *a: stamp)
    monkeypatch.setattr(run, "DEV", {"minigrid": {"8": range(100, 103)}})
    run.write_once(tmp_path / "student.json", {})
    seen = []

    def pretend(model, seed, size, paired):
        if seed == 101 and len(seen) == 1:
            raise OSError("interruption")
        seen.append(seed)
        return {"student": dict(seed=seed, steps=1, success=True)}

    monkeypatch.setattr(run, "door_world", pretend)
    with pytest.raises(OSError):
        run.evaluate_saved("minigrid", tmp_path, False)
    assert seen == [100]
    stamp["plan_sha256"] = "changed"
    with pytest.raises(ValueError, match="different experiment"):
        run.evaluate_saved("minigrid", tmp_path, False)
    stamp["plan_sha256"] = "test"
    seen.append("resume")
    assert run.evaluate_saved("minigrid", tmp_path, False)["verdict"] == "DEV"
    assert seen == [100, "resume", 101, 102]
    with pytest.raises(FileExistsError):
        run.evaluate_saved("minigrid", tmp_path, False)


def test_optimizer_learns_synthetic_xor_and_reloads_without_any_game():
    # A linear action scorer cannot separate these four rows. This is a
    # mathematical unit test, with no simulation, recordings or saved model.
    points = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], dtype=float)
    x = np.stack((points, np.full_like(points, 0.5)), axis=1)
    y = [1, 0, 0, 1]
    result = neural_fit.fit(x, y, ACTIONS, COLUMNS)
    net = load(json.loads(json.dumps(result)))
    assert [net.predict(row) for row in x] == y
