"""Missions in plain words: words choose a supported, checked mission; they never run anything."""

import json

from bot_mmorpg.plugins.mission import manager as M
from bot_mmorpg.plugins.mission import policies as P
from bot_mmorpg.plugins.mission.words import describe, parse, parse_with


def test_plain_requests_become_checked_missions():
    r = parse("Collect 10 herbs in 5 minutes")
    assert (
        r.ok
        and r.spec.kind == "farm"
        and r.spec.target == 10
        and r.spec.limits.max_seconds == 300
    )
    assert describe(r.spec) == "Collect 10 herbs. At most 3 tries and 5 minutes."
    r = parse("beat three monsters, 2 tries")
    assert (
        r.spec.kind == "fight"
        and r.spec.target == 3
        and r.spec.limits.max_attempts == 2
    )
    r = parse("walk to the flag")
    assert (
        r.spec.kind == "travel" and r.spec.target == 1 and r.notes
    )  # no number: a default, and it says so


def test_unsafe_unknown_or_too_big_requests_are_refused():
    for bad in ("buy 10 herbs", "chat with players", "trade wood"):
        assert not parse(bad).ok and "can't do that" in parse(bad).problems[0]
    assert not parse("dance").ok and not parse("").ok
    assert not parse("collect 5000 herbs").ok  # above the mission limit


def test_a_language_model_reply_is_checked_the_same_way():
    good = parse_with(
        "grab a few herbs",
        lambda p: 'Sure! {"kind": "farm", "target": 4, "minutes": 2, "tries": null}',
    )
    assert (
        good.ok
        and good.source == "ollabridge"
        and good.spec.target == 4
        and good.spec.limits.max_seconds == 120
    )
    junk = parse_with(
        "collect 6 herbs", lambda p: 'rm -rf / {"kind": "shell", "target": 1}'
    )
    assert (
        junk.ok and junk.source == "rules" and junk.spec.target == 6 and junk.notes
    )  # fell back, said so
    huge = parse_with(
        "collect herbs", lambda p: json.dumps({"kind": "farm", "target": 10**6})
    )
    assert huge.source == "rules"
    refused = parse_with("buy herbs", lambda p: '{"kind": "farm", "target": 3}')
    assert not refused.ok  # refused words stay refused whatever a model says


def test_a_word_mission_runs_in_the_mission_world():
    r = parse("walk to 2 flags")
    rep = M.MissionManager().run(r.spec, P.Teacher()).to_dict()
    assert rep["completed"] and rep["budget_violations"] == 0


def test_bot_ai_mission_command(capsys):
    from bot_mmorpg.engine import cli

    assert cli.main(["mission", "beat 2 monsters", "--run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (
        out["understood"].startswith("Beat 2 monsters") and out["result"]["completed"]
    )
    assert cli.main(["mission", "buy wood"]) == 2
