"""The "Up next" list (owner, 2027-01-02): similar videos, and tutorials with a voice before gameplay without sound."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"
GAMES = json.loads((DOCS / "games/catalog.json").read_text(encoding="utf-8"))["games"]
JS = """
global.window = {}; require(process.argv[1]);
const games = require(process.argv[2]).games, asks = JSON.parse(process.argv[3]);
console.log(JSON.stringify(asks.map(([id, clip, seen]) =>
  window.BotRecommend.next(games.find(g => g.id === id), clip, games, seen)
    .map(x => x.game.id + (x.clip ? "/" + x.clip.kind : "")))));
"""


def ask(*asks):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    files = [str(DOCS / "games/recommend.js"), str(DOCS / "games/catalog.json")]
    run = subprocess.run(
        ["node", "-e", JS, *files, json.dumps(asks)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(run.stdout)


def test_every_video_gets_tutorials_first_and_every_other_game_once():
    voice = {g["id"] for g in GAMES if g.get("tutorial")}
    for g, picks in zip(GAMES, ask(*[[g["id"], "tutorial", {}] for g in GAMES])):
        others = [p for p in picks if "/" not in p]
        assert sorted(others) == sorted(x["id"] for x in GAMES if x["id"] != g["id"])
        has_voice = [p in voice for p in others]
        assert has_voice == sorted(has_voice, reverse=True), g["id"]


def test_similar_games_come_first():
    kart, star, block = ask(
        ["supertuxkart-play", "tutorial", {}],
        ["starcraft2-bot", "tutorial", {}],
        ["luanti-wood", "tutorial", {}],
    )
    genre = {g["id"]: g["genre"] for g in GAMES}
    assert all(genre[p] in ("racing", "driving") for p in kart[:5])
    assert star[:2] == ["starcraft2-bot/episode-terran", "starcraft2-bot/episode-zerg"]
    assert all(genre[p] == "strategy" for p in star[2:6])
    assert all(genre[p] in ("survival", "rpg") for p in block[:5])


def test_silent_gameplay_leads_to_its_own_tutorial_and_seen_videos_go_last():
    silent, again = ask(
        ["supertuxkart-play", "gameplay", {}],
        ["supertuxkart-play", "tutorial", {"speed-dreams-driver": 1}],
    )
    assert silent[0] == "supertuxkart-play/tutorial"
    assert again[0] != "speed-dreams-driver"
    voice = {g["id"] for g in GAMES if g.get("tutorial")}
    assert (
        again.index("speed-dreams-driver") == len([p for p in again if p in voice]) - 1
    )


def test_it_is_an_addition_and_keeps_nothing_about_the_visitor():
    store = (DOCS / "games/store.js").read_text(encoding="utf-8")
    assert "window.BotRecommend ?" in store  # without the file: the old order
    assert (
        ".map(card)" not in store
    )  # map adds a number, which card() would take for a video
    code = store + (DOCS / "games/recommend.js").read_text(encoding="utf-8")
    assert "localStorage" not in code and "sessionStorage" not in code
    for page in ("games.html", "roadmap.html"):
        text = (DOCS / page).read_text(encoding="utf-8")
        assert text.index("games/recommend.js") < text.index("games/store.js")
    for g in GAMES:
        for m in g["media"]:
            assert not m.get("still") or (DOCS / m["still"]).is_file()
