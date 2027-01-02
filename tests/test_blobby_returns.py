"""Practice corrections, invariance and observation-only neural Play."""

import numpy as np
import pytest
from bot_mmorpg.plugins.gameplay import volley_return as network
from devtools.blobby_volley import returns, matches


def example(right=False):
    own = (168.5, 455.5, 0, 0)
    other = (610, 455.5, 0, 0)
    if right:
        own, other = (190, 455.5, 0, 0), (631.5, 455.5, 0, 0)
    return dict(
        raw=(
            0,
            *own,
            *other,
            600 if right else 200,
            300.5,
            0,
            0,
            0,
            0,
            int(right),
            0,
            0,
            0,
            0,
            -1,
            0,
            0,
            0,
        ),
        side="right" if right else "left",
        done=False,
    )


def test_reflection_and_no_identifiers():
    left = example()
    right = dict(example(True), opponent="hidden", tick=55, score=1)
    assert network.features(left) == network.features(right)
    right["raw"] = (21, *right["raw"][1:13], 1, 2, *right["raw"][15:])
    assert network.features(left) == network.features(right)
    assert len(network.features(right)) == len(network.FIELDS)
    assert returns.teacher(left) == returns.teacher(right) == (0, 1)


def test_no_coach_at_play(monkeypatch):
    def forbidden(*args):
        pytest.fail("teacher called")

    monkeypatch.setattr(returns, "teacher", forbidden)
    model = [np.zeros(s).tolist() for s in network.SHAPES]
    model[-1] = [0, 0, 1, 0, 1]
    packet = dict(features=list(network.FIELDS), schema=network.SCHEMA, layers=model)
    player = network.load_model(packet)
    assert network.predict(player, example()) == (1, 1)
    assert network.predict(player, example(True)) == (-1, 1)
    model[-1][0] = float("nan")
    with pytest.raises(ValueError):
        network.load_model(packet)


def test_correction_includes_winning_action_and_skips_end(monkeypatch):
    class Session:
        def __init__(self, **config):
            self.state = example(bool(config["player"]))

        def step(self, move, jump):
            assert (move, jump) == (1, 0)
            return dict(done=True, won=True, score=3, rival=1, tick=1, timeout=False)

        def close(self):
            pass

    monkeypatch.setattr(returns, "Session", Session)
    rows = []
    returns.match(returns.CORRECTIONS[0], lambda s: (1, 0), rows)
    assert len(rows) == 1 and rows[0][-2:] == (1, 1)


def test_split_isolation(monkeypatch):
    assert len(returns.FINAL) == 48 and len(returns.DIAGNOSTIC) == 36
    assert len(returns.CORRECTIONS) == 12
    assert all(c["player"] != c["server"] for c in returns.CORRECTIONS)
    assert {c["seed"] for c in returns.CORRECTIONS + returns.LESSONS} == {352, 353}
    monkeypatch.setattr(
        returns, "Session", lambda **kw: pytest.fail("launched a match")
    )
    for config in (returns.DIAGNOSTIC[0], matches.DEVELOPMENT[0], returns.FINAL[0]):
        with pytest.raises(ValueError):
            returns.match(config, returns.teacher, examples=[])
        with pytest.raises(ValueError):
            returns.match(config, returns.teacher, trace=[])
    for bad in ([], np.zeros((2, 4)), np.full((2, len(network.FIELDS) + 2), np.nan)):
        with pytest.raises(ValueError):
            returns.fit(bad)
