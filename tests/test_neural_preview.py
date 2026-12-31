"""ModelHub local previews use reviewed data, fixed demo worlds and local controls."""

import hashlib
import json

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import (
    adapter,
    doorkey_observation as door,
    local_student,
    neural_player,
    neural_preview as preview,
    neural_ranker,
    packages,
)
from bot_mmorpg.plugins.gameplay.play import PlayManager


def data(root, game, /, **changes):
    folder = root / preview.FOLDER / game
    folder.mkdir(parents=True)
    actions, features = neural_player.specs(game)
    zeros = [0.0] * neural_ranker.WIDTH
    network = dict(
        schema=neural_ranker.SCHEMA,
        actions=actions,
        features=features,
        hidden=[zeros] * len(features),
        bias=zeros,
        output=zeros,
    )
    model = dict(schema="neural-player.v1", game=game, network=network)
    if game == "crafter":
        model["terrain"] = dict(
            schema="crafter-tiles.v1",
            classes=["blocked", "open", "tree"],
            coef=[[0, 1, 0]] * 21,
        )
    raw = json.dumps(model).encode()
    digest = hashlib.sha256(raw).hexdigest()
    report = dict(game=game, verdict="PASS", weights_sha256=digest)
    report.update(changes)
    evidence = json.dumps(report).encode()
    (folder / "report.json").write_bytes(evidence)
    (folder / "student.json").write_bytes(raw)
    return folder, (digest, hashlib.sha256(evidence).hexdigest())


@pytest.mark.parametrize("game", ["crafter", "minigrid"])
def test_needs_the_local_game_and_rechecks_at_play(tmp_path, monkeypatch, game):
    manager = PlayManager(tmp_path)
    folder, pins = data(tmp_path, game)
    monkeypatch.setattr(preview, "_have", lambda *args: True)
    monkeypatch.setattr(preview, "PINS", {})
    local_student.register(manager, tmp_path)
    assert not manager.policies()
    monkeypatch.setitem(preview.PINS, game, pins)
    monkeypatch.setattr(preview, "_have", lambda *args: False)
    local_student.register(manager, tmp_path)
    assert not manager.policies()
    monkeypatch.setattr(preview, "_have", lambda *args: True)
    local_student.register(manager, tmp_path)
    policy = manager._policies[f"mine:{game}-neural"]
    assert policy.source == "policy" and policy.game_id == game
    assert policy.max_steps == (300 if game == "crafter" else 100)
    board = np.zeros((8, 8, 3), np.uint8)
    board[1, 1, 0] = door.AGENT
    image = np.zeros((64, 64, 3), np.uint8) if game == "crafter" else board
    decide = policy.policy_factory(None)
    assert decide(adapter.Observation(0, 0, image)) == {
        "move": 1 if game == "crafter" else 0
    }
    for name in ("student.json", "report.json"):
        path = folder / name
        raw = path.read_bytes()
        path.write_bytes(raw + b" ")
        with pytest.raises(ValueError, match="changed"):
            policy.policy_factory(None)
        path.write_bytes(raw)


@pytest.mark.parametrize(
    "bad", [{"verdict": "FAIL"}, {"game": "crafter"}, {"weights_sha256": "0" * 64}]
)
def test_reviewed_bytes_also_need_the_matching_pass(tmp_path, monkeypatch, bad):
    _, pins = data(tmp_path, "minigrid", **bad)
    monkeypatch.setattr(preview, "PINS", {"minigrid": pins})
    monkeypatch.setattr(preview, "_have", lambda *args: True)
    manager = PlayManager(tmp_path)
    local_student.register(manager, tmp_path)
    assert not manager.policies()


def test_doorkey_is_local_only_even_with_a_store_manifest(tmp_path):
    assert "minigrid" in adapter.ALLOWED_OFFLINE_GAMES
    assert "minigrid" not in packages.PLAYERS
    folder = tmp_path / "premium/store/demo"
    folder.mkdir(parents=True)
    (folder / "store_source.json").write_text(
        json.dumps(dict(approved=True, kind="runnable"))
    )
    (folder / "play_manifest.json").write_text(
        json.dumps(
            dict(
                schema="play-package.v1",
                game_id="minigrid",
                kind="runnable",
                evidence={"verdict": "PASS"},
            )
        )
    )
    manager = PlayManager(tmp_path)
    rows = packages.register_installed(manager, tmp_path)
    assert len(rows) == 1 and not rows[0]["playable"]
    assert rows[0]["reason"] == packages.COMING_SOON
    assert not manager.policies()


def test_neural_demo_seeds_and_pending_maps_are_separate(monkeypatch):
    monkeypatch.setattr(local_student.PreviewAdapter, "_pending", object())
    assert preview.CrafterPreview._pending is None
    assert preview.CrafterPreview.demo_seed == 19581
    assert preview.MiniGridPreview.demo_seed == 881
    for factory in (preview.CrafterPreview, preview.MiniGridPreview):
        with pytest.raises(ValueError, match="demonstration world"):
            factory().reset(0, "play")


def test_doorkey_maps_each_index_and_never_acts_on_release(monkeypatch):
    pygame = pytest.importorskip("pygame")
    moves = []

    class Board:
        def step(self, action):
            moves.append(action)
            return (
                {"image": "symbolic"},
                1,
                len(moves) == len(door.CONTROLS),
                False,
                {"secret": 1},
            )

        def close(self):
            self.closed = True

    scene = preview.MiniGridPreview()
    scene.env = board = Board()
    monkeypatch.setattr(pygame.event, "get", lambda: [])
    for i in range(len(door.CONTROLS)):
        scene.step(scene.neutral_action())
        scene.step(scene.clamp({"move": i}))
    assert moves == [0, 1, 2, 3, 5]
    assert scene.observe().image == "symbolic" and not scene.observe().info
    assert scene.status()["success"] and scene.status()["steps"] == len(moves)
    scene.stop()
    assert board.closed and scene.env is None
