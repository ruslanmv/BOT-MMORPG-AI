"""Synthetic observations only. Keep the frozen features and the new runtime separate."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import crafter_observation as crafter
from bot_mmorpg.plugins.gameplay import crafter_policy, crafter_student
from bot_mmorpg.plugins.gameplay import doorkey_observation as door
from bot_mmorpg.plugins.gameplay import neural_player, neural_ranker
from devtools.minigrid import doorkey


def terrain():
    coef = np.zeros((crafter.TILE_FEATURES, 3))
    coef[:3] = np.eye(3)
    return dict(
        schema=crafter.SCHEMA, classes=list(crafter.CLASSES), coef=coef.tolist()
    )


def scene():
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    image[1:-1, 1:-1, 0] = door.EMPTY
    image[3, :, 0] = 2
    image[1, 2, 0] = door.AGENT
    image[2, 2, 0] = door.KEY
    image[3, 2] = (door.DOOR, 0, 2)
    image[6, 6, 0] = door.GOAL
    return image


def test_crafter_features_and_memory_match_frozen_student():
    assert neural_player.specs("crafter") == (
        crafter_student.ACTIONS,
        crafter_student.FEATURES,
    )
    assert crafter.CODES == crafter_student.CODES
    new = crafter.Encoder(terrain())
    old = crafter_student.Encoder(terrain())
    rng = np.random.default_rng(42)
    for index, wood in enumerate((0, 0, 1, 2, 3, 4, 2)):
        image = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
        if index < 2:
            image[:] = (0, 255, 0)  # exercise movement and visit memory
        np.testing.assert_array_equal(
            crafter.features(image), crafter_policy.features(image)
        )
        context = {"wood": wood}
        np.testing.assert_array_equal(
            new.encode(image, context), old.encode(image, context)
        )
        new.advance(index)
        old.advance(index)
        assert (new.pos, new.visits, new.facing) == (old.pos, old.visits, old.facing)


def test_doorkey_features_match_frozen_student():
    assert neural_player.specs("minigrid") == (doorkey.ACTIONS, doorkey.FEATURES)
    assert door.CONTROLS == doorkey.CONTROLS
    image = scene()
    for facing in range(4):
        image[1, 2, 2] = facing
        for key, state in ((door.KEY, 2), (door.EMPTY, 2), (door.EMPTY, 0)):
            image[2, 2, 0] = key
            image[3, 2, 2] = state
            np.testing.assert_array_equal(
                door.candidates(image), doorkey.candidates(image)
            )


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), "0", -1e5, 1e5])
def test_bad_terrain_rejected(value):
    data = terrain()
    data["coef"][0][0] = value
    with pytest.raises(ValueError):
        crafter.Encoder(data)


def test_checkpoint_bound_to_game_and_input_schema():
    ckpt = {"schema": "neural-player.v1", "game": "minigrid", "network": {}}
    with pytest.raises(ValueError, match="unknown"):
        neural_player.specs("unlisted")
    for game, data in (
        ("crafter", ckpt),
        ("crafter", dict(ckpt, game="crafter")),
        ("minigrid", dict(ckpt, terrain=terrain())),
        ("minigrid", dict(ckpt, schema="other")),
        ("minigrid", dict(ckpt, network=[])),
    ):
        with pytest.raises(ValueError, match="checkpoint"):
            neural_player.Player(game, data)
    with pytest.raises(ValueError):
        crafter.Encoder(terrain()).encode(None, {"wood": True})
    with pytest.raises(ValueError):
        door.candidates(np.zeros_like(scene()))


def checkpoint(game, feature):
    """Route one input to the score through a single active hidden unit."""
    actions, features = neural_player.specs(game)
    hidden = np.zeros((len(features), neural_ranker.WIDTH))
    hidden[features.index(feature), 0] = 1
    network = dict(
        schema=neural_ranker.SCHEMA,
        actions=list(actions),
        features=list(features),
        hidden=hidden.tolist(),
        bias=[0] * neural_ranker.WIDTH,
        output=[1] + [0] * (neural_ranker.WIDTH - 1),
    )
    data = {"schema": "neural-player.v1", "game": game, "network": network}
    if game == "crafter":
        data["terrain"] = terrain()
    return data


def test_prediction_alone_selects_the_action():
    rgb = np.zeros((64, 64, 3), dtype=np.uint8)
    for i, name in enumerate(crafter.ACTIONS):
        feature = name if i < 4 else name + ".bias"
        agent = neural_player.Player("crafter", checkpoint("crafter", feature))
        # Even with enough wood for a table, no recipe may override the network.
        assert agent.act(rgb, {"inventory": {"wood": 3}}) == crafter.CODES[i]
    agent = neural_player.Player("minigrid", checkpoint("minigrid", "toggle"))
    assert agent.act(scene()) == 4  # the simulator wrapper translates toggle to 5


def test_player_imports_without_teachers_or_simulators(tmp_path):
    # Isolate a fresh interpreter from historical modules imported for parity above.
    package = tmp_path / "runtime"
    package.mkdir()
    root = Path(neural_player.__file__).parent
    for name in (
        "neural_player",
        "neural_ranker",
        "crafter_observation",
        "doorkey_observation",
    ):
        file = root / (name + ".py")
        (package / file.name).write_bytes(file.read_bytes())
    subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            """
import json, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from runtime import neural_player
for game, model, image in json.load(sys.stdin):
    neural_player.Player(game, model).act(np.array(image, dtype=np.uint8))
for name in sys.modules:
    assert name.split(".")[0] not in {"devtools", "bot_mmorpg", "crafter", "minigrid"}, name
""",
            str(tmp_path),
        ],
        input=json.dumps(
            [
                (
                    "crafter",
                    checkpoint("crafter", "left"),
                    np.zeros((64, 64, 3)).tolist(),
                ),
                ("minigrid", checkpoint("minigrid", "left"), scene().tolist()),
            ]
        ),
        text=True,
        check=True,
    )
