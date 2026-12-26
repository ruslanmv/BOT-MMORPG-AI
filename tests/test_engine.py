"""bot_mmorpg.engine: a thin front door that reuses existing parts (docs/vision.md, Phase 2)."""

import json

import pytest

from bot_mmorpg.engine import Agent, Environment, list_games, list_models
from bot_mmorpg.engine import cli


def test_builtin_world_evaluates_with_the_mission_manager():
    env = Environment.load("mission_sim")
    assert "evaluate" in env.supports
    r = Agent.load("teacher").evaluate(env, episodes=2, mission="travel")
    assert (
        r["completion_rate"] == 1.0
        and r["budget_violations"] == 0
        and r["missions"] == 2
    )
    assert (
        Agent.load("random").evaluate(env, episodes=1, mission="farm")["missions"] == 1
    )


def test_catalog_games_say_honestly_what_they_support():
    games = {g["game_id"]: g for g in list_games()}
    assert "mission_sim" in games and len(games) > 10
    stk = Environment.load("supertuxkart-play")
    assert stk.supports == ["watch", "play"]
    with pytest.raises(NotImplementedError):
        Agent.load("teacher").evaluate(stk, episodes=1)
    with pytest.raises(NotImplementedError):
        stk.world()
    with pytest.raises(KeyError):
        Environment.load("no-such-game")
    with pytest.raises(KeyError):
        Agent.load("no-such-agent")
    assert any(m["where"] == "online" for m in list_models())


def test_cli_lists_evaluates_and_explains_play(capsys):
    assert cli.main(["list", "--games"]) == 0
    assert "mission_sim" in capsys.readouterr().out
    assert (
        cli.main(
            ["evaluate", "--agent", "teacher", "--mission", "fight", "--episodes", "1"]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["completion_rate"] == 1.0
    assert cli.main(["play", "--game", "supertuxkart-play"]) == 0
    assert "▶ Play" in capsys.readouterr().out
    assert cli.main(["play", "--game", "nope"]) == 2
