import json

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay.crafter_policy import (
    CLASSES,
    FEATURES,
    SCHEMA,
    Policy,
    features,
    recipe,
)
from devtools.crafter import evaluate, train


def weights():
    return dict(
        schema=SCHEMA,
        classes=list(CLASSES),
        coef=[[0.0, 0.0, 0.0] for _ in range(FEATURES)],
    )


def test_train_validation_final_worlds_do_not_overlap():
    valid = set(evaluate.SEEDS["validation"])
    final = set(evaluate.SEEDS["final"])
    assert len(valid) == 20 and len(final) == 40
    assert not valid & final and not (valid | final) & set(train.TRAIN)
    assert 15501 not in valid | final | set(train.TRAIN)


def test_features_exclude_hud_and_border():
    obs = np.zeros((64, 64, 3), dtype=np.uint8)
    base = features(obs)
    obs[49:] = 255
    obs[:, 63:] = 200
    assert base.shape == (63, FEATURES)
    np.testing.assert_array_equal(features(obs), base)
    with pytest.raises(ValueError):
        features(obs[:63])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 1e20, "3", True])
def test_bad_coefficients_refused(bad):
    w = weights()
    w["coef"][0][0] = bad
    with pytest.raises(ValueError):
        Policy(w)


def test_replan_around_blocked_tile():
    grid = np.zeros((7, 9), dtype=int)
    grid[2, 4:7] = 1
    grid[3, 6] = 2
    assert Policy(weights())._plan(grid) == 3


def test_tree_prediction_drives_action_and_no_truth_needed():
    obs = np.zeros((64, 64, 3), dtype=np.uint8)
    obs[21:28, 35:42, 0] = 255
    w = weights()
    w["coef"][0][2] = 1.0
    bot = Policy(json.loads(json.dumps(w)))
    assert bot.act(obs, {}) == 2
    assert bot.act(obs, {"inventory": {"wood": 1}}) == 5
    assert bot.act(obs, {"inventory": {"wood": 3}}) == 8
    assert bot.act(obs, {"inventory": {"wood": 1}}) == 11
    assert recipe(3, 3, 8) is None


def test_ridge_needs_all_classes():
    with pytest.raises(ValueError):
        train.fit([(np.zeros((63, FEATURES)), np.zeros(63))])


def results(hybrid, blind, random):
    return [
        {
            p: dict(seed=seed, player=p, steps=10, success=i < count, dead=False)
            for p, count in zip(evaluate.PLAYERS, [hybrid, blind, random])
        }
        for i, seed in enumerate(evaluate.SEEDS["final"])
    ]


def test_needs_both_absolute_and_relative_score_and_complete_evidence():
    assert evaluate.score(results(32, 28, 2), "final")["verdict"] == "PASS"
    assert evaluate.score(results(31, 2, 2), "final")["verdict"] == "FAIL"
    assert evaluate.score(results(40, 2, 37), "final")["verdict"] == "FAIL"
    rows = results(40, 2, 2)
    rows[-1] = rows[0]
    with pytest.raises(ValueError):
        evaluate.score(rows, "final")
    with pytest.raises(ValueError):
        evaluate.score(rows[:30], "final")
