"""One place for game permissions (owner, 2026-12-26): six separate abilities, levels, user overrides, never-list."""

import json

import pytest

from bot_mmorpg.config import game_permissions as gp


def test_six_separate_abilities_with_levels():
    rules = gp.load(user=None)
    p = gp.for_game("genshin_impact", rules)
    assert set(p) == set(gp.CAPABILITIES)
    assert (
        p["record"].level == "yes"
        and p["train"].level == "yes"
        and p["infer"].level == "yes"
    )
    assert p["execute"].level == "owner" and p["publish"].level == "no"
    assert gp.can("genshin_impact", "execute", owner_named=True, rules=rules)
    assert not gp.can(
        "genshin_impact", "execute", switched_on=True, rules=rules
    )  # "on for every game" is not enough
    assert not gp.can("fortnite", "execute", owner_named=True, rules=rules)
    assert gp.can("some_new_game", "train", rules=rules) and not gp.can(
        "some_new_game", "execute", rules=rules
    )
    assert gp.can("some_new_game", "execute", switched_on=True, rules=rules)
    assert gp.can("mission_sim", "simulate", rules=rules) and not gp.can(
        "some_new_game", "simulate", rules=rules
    )


def test_things_no_file_can_switch_on():
    for c in (
        "console_control",
        "memory_reading",
        "anti_cheat_bypass",
        "private_apps",
        "system_shortcuts",
    ):
        assert not gp.can("mission_sim", c, owner_named=True, switched_on=True)


def test_a_player_adds_a_game_in_their_own_file(tmp_path):
    mine = tmp_path / "permissions.json"
    mine.write_text(json.dumps({"games": {"hades": {"name": "Hades", "executables": ["Hades.exe"], "execute": "yes"},
                                          "genshin_impact": {"publish": "no"}}}))  # fmt: skip
    rules = gp.load(user=mine)
    assert gp.game_of_exe("HADES.EXE", rules) == "hades" and gp.can(
        "hades", "execute", rules=rules
    )
    assert (
        gp.for_game("genshin_impact", rules)["execute"].level == "owner"
    )  # only the changed field changes
    mine.write_text(json.dumps({"games": {"x": {"execute": "sometimes"}}}))
    with pytest.raises(gp.PermissionError_):
        gp.load(user=mine)


def test_publish_rules_agree_with_the_publishing_guardrail():
    import sys
    from pathlib import Path

    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "devtools" / "next_games")
    )
    import rights

    rules = gp.load(user=None)
    for row in gp.table(rules):
        if (
            row["publish"] == "no"
        ):  # we publish nothing: rights.py must not call it free to publish
            name = row["name"]
            cat = (
                rights.OVERRIDES.get(name, {}).get("category")
                or rights.default_rights({"title": name})["category"]
            )
            assert cat != "distribution_eligible", name
