"""The Dashboard starts with free games, so that everybody (and our public videos) can begin without buying anything."""

import re
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / "tauri-ui" / "main.js").read_text(
    encoding="utf-8"
)
PRESETS = JS.split("const GAME_PRESETS = {", 1)[1].split("\n};", 1)[0]


def test_free_games_come_first_and_no_game_was_removed():
    ids = re.findall(r'^    id: "(\w+)"', PRESETS, re.M)
    assert ids[:3] == ["supertuxkart", "veloren", "luanti"]
    assert {
        "genshin_impact",
        "world_of_warcraft",
        "guild_wars_2",
        "custom",
    } <= set(ids)
    assert len(ids) == len(set(ids))
    assert PRESETS.count("free: true") == 3


def test_the_default_game_did_not_change():
    # recordings are stored under the game's id: a new default would hide the ones players already have
    assert 'const DEFAULT_GAME_ID = "genshin_impact";' in JS
    assert "localStorage.getItem('selected_game_preset') || 'genshin_impact'" in JS


def test_free_games_are_also_in_the_modelhub_list_without_doubles():
    assert "GAME_PRESETS[g.id].free && !known.has(g.id)" in JS


def test_the_modelhub_game_box_follows_the_chosen_game():
    body = JS.split("function applyGamePreset(", 1)[1].split("\n}\n", 1)[0]
    assert "hubGame.value = gameId" in body
