"""In-memory checks, no optional game install or evaluation seeds needed."""

import numpy as np
import pytest

from devtools.minigrid import doorkey as game
from devtools.minigrid import pilot


def scene():
    image = np.zeros((7, 7, 3), dtype=np.uint8)
    kind = image[:, :, 0]
    kind[1:-1, 1:-1] = game.EMPTY
    kind[3, :] = 2
    image[3, 2] = (game.DOOR, 0, 2)
    kind[1, 2] = game.AGENT
    kind[2, 2] = game.KEY
    kind[5, 5] = game.GOAL
    return image


def test_key_then_door_changes_geometry():
    image = scene()
    first = game.candidates(image)
    assert first[3, game.FEATURES.index("pickup_key")] == 1
    assert pilot.script(image) == 3
    assert not first[:, game.FEATURES.index("goal_progress")].any()
    image[1, 2, 0] = game.EMPTY
    image[2, 2, 0] = game.AGENT
    assert pilot.script(image) == 4
    assert game.CONTROLS[4] == 5
    assert game.candidates(image)[4, game.FEATURES.index("toggle_with_key")] == 1
    image[3, 2, 2] = 0
    assert game.candidates(image)[2, game.FEATURES.index("goal_progress")] == 1
    assert pilot.script(image) == 2


def test_weights_choose_without_script(monkeypatch):
    def forbidden(*args):
        raise AssertionError("script called at inference")

    monkeypatch.setattr(pilot, "script", forbidden)
    weights = [0.0] * len(game.FEATURES)
    config = dict(
        schema="action-ranker.v1",
        actions=list(game.ACTIONS),
        features=list(game.FEATURES),
        weights=weights,
    )
    weights[1] = 1.0
    assert game.Player(config).act(scene()) == 1
    weights[3] = 2.0
    assert game.Player(config).act(scene()) == 3
    config["actions"].reverse()
    with pytest.raises(ValueError):
        game.Player(config)


def test_disjoint_practice_groups_and_scoring():
    groups = [pilot.TRAIN, pilot.DEV, *pilot.CHECK.values()]
    assert len(set().union(*groups)) == sum(map(len, groups))
    rows = [dict(success=True, steps=8), dict(success=False, steps=1)]
    assert pilot.score(rows) == dict(wins=1, worlds=2, mean_capped=54)
