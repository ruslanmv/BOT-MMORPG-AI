"""Players should reach a real tutorial or a runnable model from the home page."""

import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
HOME = (DOCS / "index.html").read_text(encoding="utf-8")


def test_the_first_thing_people_see_is_our_best_looking_game():
    """Owner, 2027-01-02: the home page starts with StarCraft II, then the best-looking games."""
    games = json.loads((DOCS / "games/catalog.json").read_text(encoding="utf-8"))
    by_id = {game["id"]: game for game in games["games"]}
    first = min(
        (g for g in by_id.values() if g.get("featured")), key=lambda g: g["featured"]
    )
    hero = HOME.split('<section class="hero">')[1].split("</section>")[0]
    assert (
        'href="games.html"' in hero
        and f'?watch={first["id"]}&amp;clip=tutorial"' in hero
    )
    library = HOME.split('<section id="library">')[1].split("</section>")[0]
    assert HOME.index('id="library"') < HOME.index('id="features"')
    shown = re.findall(r"\?watch=([\w-]+)&amp;clip=tutorial", library)
    times = re.findall(r'class="time">&#9654; ([\d:]+)<', library)
    assert len(shown) == len(times) == 9 and first["id"] not in shown
    for game, time in zip(shown, times):
        assert by_id[game]["audience"] == "public", game  # never a test world
        assert by_id[game]["tutorial"]["duration"] == time, game
    for picture in re.findall(r'<img src="([^"]+)"', hero + library):
        assert (DOCS / picture).is_file(), picture


def test_the_home_page_never_shows_a_simple_looking_game():
    """Owner, 2027-01-02: "The main page should always display the best ever top rated games good looking".

    A new game comes on this list only when it looks as good as these. All other games stay in the Game Library.
    """
    best = {
        "flightgear-play",
        "starcraft2-bot",
        "speed-dreams-driver",
        "supertuxkart-play",
        "bar-tank-commander",
        "gfootball-neural",
        "zero-k-bot",
        "0ad-bot",
        "supertux-player",
        "luanti-wood",
    }
    pictures = {
        "starcraft2-battle",
        "speed-dreams-driver",
        "supertuxkart-play",
        "bar-tank-commander",
        "gfootball-home",
        "zero-k-bot",
        "0ad-home",
        "supertux-player",
        "luanti-wood",
        "xonotic-home",
        "flightgear-play",
    }
    assert set(re.findall(r"games\.html[?#](?:watch|game)=([\w-]+)", HOME)) <= best
    assert set(re.findall(r"images/catalog/(?:640/)?([\w-]+)\.", HOME)) <= pictures
    for simple in (
        "crafter",
        "miniworld",
        "carracing",
        "metadrive",
        "flare",
        "minigrid",
    ):
        assert simple not in HOME.lower(), simple


def test_desktop_steps_use_app_labels_and_separate_watch_only_models():
    steps = HOME.split('<section id="features">')[1].split("</section>")[0]
    labels = (
        "ModelHub",
        "Download models",
        "Runnable",
        ">Download<",
        ">Play<",
        ">Stop<",
    )
    positions = [steps.index(label) for label in labels]
    assert positions == sorted(positions)
    assert "Learned (watches)" in steps
    assert 'href="https://github.com/ruslanmv/BOT-MMORPG-AI/releases"' in HOME
    assert "24/7" not in HOME and "Day-One Support" not in HOME
