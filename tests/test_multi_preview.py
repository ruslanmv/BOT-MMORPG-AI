"""Private Split the pack adapter tests. Only fixtures and practice starts are used."""

import base64
import hashlib
import io
import json
from types import SimpleNamespace

import pytest

from bot_mmorpg.plugins.gameplay import factory_preview, games, packages
from bot_mmorpg.plugins.gameplay import foobillard_multi_shots as game
from bot_mmorpg.plugins.gameplay.adapter import AdapterError
from bot_mmorpg.plugins.gameplay.games import foobillard_multi as multi
from bot_mmorpg.plugins.gameplay.neural_ranker import SCHEMA, WIDTH
from bot_mmorpg.plugins.gameplay.play import PlayManager
from devtools.foobillard_multi.app_check import verify_play

TABLE = (-0.34 + 0j, 0j, 0.3 + 0.8j, 0.3 - 0.8j, -0.25 - 0.8j)
END = (0j, 0.55 + 0j, *TABLE[2:])
POT = (-1, 0, -1, -1, -1)
KEY = "foobillard_multi"


def student():
    # A one-neuron fixture that always scores the first firm option highest.
    rows = [[0] * WIDTH for _ in game.FEATURES]
    rows[game.FEATURES.index("speed")][0] = 1
    return dict(
        schema=SCHEMA,
        actions=list(game.ACTIONS),
        features=list(game.FEATURES),
        hidden=rows,
        bias=[0] * WIDTH,
        output=[1] + [0] * (WIDTH - 1),
    )


def install(tmp_path, monkeypatch, key):
    directory = tmp_path / factory_preview.FOLDER / key
    directory.mkdir(parents=True)
    data = json.dumps(student()).encode()
    weights = hashlib.sha256(data).hexdigest()
    report = json.dumps(
        dict(
            game=key, schema="factory-score.v1", verdict="PASS", weights_sha256=weights
        )
    ).encode()
    (directory / "student.json").write_bytes(data)
    (directory / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS, key, (weights, hashlib.sha256(report).hexdigest())
    )
    return directory


@pytest.fixture
def practice(monkeypatch):
    calls = []

    def layout(split, seed):
        assert split == "practice"
        return TABLE

    def shoot(shots, *, trace):
        assert trace
        ((table, shot),) = shots
        assert table == TABLE
        calls.append(shot)
        return [game.Result(1, POT, (TABLE, END), shot)]

    monkeypatch.setattr(game, "layout", layout)
    monkeypatch.setattr(game, "shoot", shoot)
    monkeypatch.setattr(multi.table, "FRAME_SECONDS", 0.002)
    monkeypatch.setattr(multi, "ready", lambda: True)
    return calls


def test_one_ranked_call_one_engine_shot_then_motion_only(practice):
    pytest.importorskip("PIL")
    actor = multi.FoobillardAdapter()
    obs = actor.reset(17, "play")
    assert obs.info == {"table": TABLE}
    policy = multi.make_policy(student())
    assert actor.game_id == "foobillard"
    with pytest.raises(AdapterError, match="Unknown called shot"):
        actor.step({"strike": True, "shot": 1.5})
    with pytest.raises(AdapterError):
        actor.clamp({"pocket": 1})
    assert not practice
    for _ in range(multi.MAX_STEPS):
        action = policy(actor.observe())
        if practice:
            assert action == {}
        actor.step(actor.clamp(action))
        if actor.done:
            break
    assert practice == [2]
    result = actor.status()
    assert result["done"] and result["success"]
    assert (result["target"], result["pocket"], result["power"]) == game.decode(2)
    assert result["image"].startswith("data:image/png;base64,")
    from PIL import Image

    image = Image.open(io.BytesIO(base64.b64decode(result["image"].split(",")[1])))
    assert image.size == (800, 496)
    assert image.tobytes() != multi.render(actor.result, 0, 2).tobytes()


@pytest.mark.parametrize(
    "first, pockets, reason",
    [
        (1, (4, 0, -1, -1, -1), "Scratch"),
        (1, (-2, 0, -1, -1, -1), "cue ball flew off"),
        (1, (-1, 0, -1, -1, -2), "Ball 8 flew off"),
        (1, (-1, -1, -2, -1, -1), "Ball 2 flew off"),
        (1, (-1, 0, -1, 2, -1), "blocker"),
        (4, POT, "first contact"),
        (1, (-1,) * 5, "stayed"),
        (1, (-1, 3, -1, -1, -1), "called pocket"),
    ],
)
def test_fouls_and_misses_are_visible(monkeypatch, first, pockets, reason):
    actor = multi.FoobillardAdapter()
    actor.reset(18, "play")
    actor.choice = 1
    actor.result = game.Result(first, pockets, (TABLE, END), 1)
    actor.tick = multi.MAX_STEPS
    monkeypatch.setattr(actor, "live", lambda: {})
    status = actor.status()
    assert status["done"] and not status["success"] and reason in status["outcome"]


def test_both_policies_one_game_different_bundles(tmp_path, monkeypatch, practice):
    from bot_mmorpg.plugins.gameplay.games import foobillard

    monkeypatch.setattr(
        games,
        "foobillard",
        SimpleNamespace(
            ready=lambda: True,
            make_policy=lambda _: None,
            MAX_STEPS=450,
            FoobillardAdapter=foobillard.FoobillardAdapter,
        ),
    )
    install(tmp_path, monkeypatch, "foobillard")
    folder = install(tmp_path, monkeypatch, KEY)
    manager = PlayManager(tmp_path)
    rows = packages.register_installed(manager, tmp_path)
    assert [r["policy_id"] for r in rows] == [
        "factory-foobillard",
        "factory-foobillard_multi",
    ]
    assert all(r["game_id"] == "foobillard" and r["origin"] == "factory" for r in rows)
    assert not practice
    (folder / "report.json").write_text("{}")
    assert packages.register_installed(manager, tmp_path) == rows[:1]
    assert not packages.scan(tmp_path)


def test_second_policy_verifies_through_play_router(tmp_path, monkeypatch, practice):
    pytest.importorskip("PIL")
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    install(tmp_path, monkeypatch, KEY)
    result = verify_play(tmp_path)
    assert result["verdict"] == "PASS", result
    assert [r["seed"] for r in result["shots"]] == [17, 18, 19]
    assert result["stop"] == "stopped"
    assert all(shot == 2 for shot in practice)
