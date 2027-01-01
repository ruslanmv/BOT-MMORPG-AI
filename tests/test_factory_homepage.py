"""Players should reach a real tutorial or a runnable model from the home page."""

import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
HOME = (DOCS / "index.html").read_text(encoding="utf-8")


def test_first_challenge_points_to_the_public_standalone_player():
    games = json.loads((DOCS / "games/catalog.json").read_text(encoding="utf-8"))
    player = next(game for game in games["games"] if game["id"] == "crafter-play")
    assert player["listed"] and player["audience"] == "public"
    assert player["standalone"]["player_sha256"] and player["tutorial"]["video"]
    hero = HOME.split('<section class="hero">')[1].split("</section>")[0]
    assert 'href="games.html"' in hero and 'href="games.html#game=crafter-play"' in hero
    assert f'src="{player["cover"]}"' in hero and (DOCS / player["cover"]).is_file()
    assert "standalone" in hero and "Python 3.12" in hero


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
