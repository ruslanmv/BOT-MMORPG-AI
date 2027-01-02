"""No game process, evaluation opponents or prior final reports needed."""

from copy import deepcopy

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import volley_attack as driver
from devtools.blobby_volley import attacks, matches, second, stages
from devtools.game_factory import cli


def test_new_draw_keeps_the_old_matrix_and_wins():
    assert not set(attacks.OPPONENTS) & {
        c["opponent"] for c in matches.FINAL + matches.DEVELOPMENT + attacks.LESSONS
    }
    assert [c["seed"] for c in attacks.FINAL] == [
        c["seed"] + 1100 for c in matches.FINAL
    ]
    assert len(attacks.FINAL) == 48 and len(attacks.LESSONS) == 36
    for old, new in zip(matches.FINAL, attacks.FINAL):
        for k in ("delay", "player", "server"):
            assert old[k] == new[k]
    assert cli.sha(cli.ROOT / second.PLAN) == second.PLAN_SHA256


def test_training_and_video_reject_non_practice_before_native_launch(monkeypatch):
    monkeypatch.setattr(
        attacks, "Session", lambda **kw: pytest.fail("launched a match")
    )
    for start in [
        matches.DEVELOPMENT[0],
        attacks.FINAL[0],
        matches.FINAL[0],
        attacks.EXHIBITION,
    ]:
        with pytest.raises(ValueError, match="practice lessons"):
            attacks.match(start, attacks.teacher, examples=[])
    for start in [
        matches.DEVELOPMENT[0],
        attacks.FINAL[0],
        matches.FINAL[0],
        attacks.LESSONS[0],
    ]:
        with pytest.raises(ValueError, match="practice videos"):
            attacks.match(start, attacks.teacher, trace=[])


def test_reflection_and_no_teacher_in_inference(monkeypatch):
    raw = [
        0,
        191,
        440,
        -4.5,
        -12,
        659,
        455,
        4.5,
        0,
        200,
        300.5,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        -1,
        0,
        0,
        0,
    ]
    left = dict(raw=raw, side="left")
    right = dict(
        raw=[
            0,
            141,
            455,
            -4.5,
            0,
            609,
            440,
            4.5,
            -12,
            600,
            300.5,
            0,
            0,
            0,
            0,
            1,
            0,
            0,
            0,
            0,
            -1,
            0,
            0,
            0,
        ],
        side="right",
    )
    np.testing.assert_array_equal(driver.features(left), driver.features(right))
    assert attacks.teacher(left) == (0, 1)
    raw[5] = 580
    assert attacks.teacher(left) == (0, 0)
    raw[5] = 659
    monkeypatch.setattr(attacks, "teacher", lambda *_: pytest.fail("script in student"))
    layers = [np.zeros(shape).tolist() for shape in driver.SHAPES]
    layers[-1] = [0, 0, 1, 0, 1]
    bundle = dict(schema=driver.SCHEMA, features=list(driver.FIELDS), layers=layers)
    net = driver.load_model(bundle)
    assert driver.predict(net, dict(left, opponent="unseen", score=50)) == (1, 1)
    assert driver.predict(net, right) == (-1, 1)
    layers[-1][0] = float("nan")
    with pytest.raises(ValueError):
        driver.load_model(bundle)
    with pytest.raises(ValueError):
        driver.load_model(dict(bundle, schema="blobby-volley.mlp.v1"))


def test_v2_wins_on_both_opponents_and_keeps_timeout():
    def row(c, i, count):
        win = i % 48 < count
        return dict(
            c,
            score=3 if win else 2,
            rival=0,
            ticks=200 if win else 13500,
            won=win,
            timeout=not win,
        )

    scores = {
        name: [row(c, i, 12) for i, c in enumerate(attacks.FINAL)]
        for name in stages.DRIVERS
    }
    scores["student"] = [row(c, i, 24) for i, c in enumerate(attacks.FINAL)]
    assert not stages.passed(scores, attacks.FINAL)
    scores["student"] = [
        row(c, i // 2, 12) if i < 24 else row(c, i, 0)
        for i, c in enumerate(attacks.FINAL)
    ]
    scores["student"][0] = row(attacks.FINAL[0], 1, 0)
    scores["student"][24] = row(attacks.FINAL[24], 0, 1)
    assert stages.passed(scores, attacks.FINAL)
    changed = deepcopy(scores)
    changed["untrained"][12] = row(attacks.FINAL[12], 0, 1)
    assert not stages.passed(changed, attacks.FINAL)
    with pytest.raises(ValueError):
        stages.passed(scores)
