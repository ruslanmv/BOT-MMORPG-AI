"""The "How to" videos inside the Game library read their list from docs/games/howto.json."""

import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
LIST = json.loads((DOCS / "games" / "howto.json").read_text(encoding="utf-8"))
JS = (DOCS / "games" / "howto.js").read_text(encoding="utf-8")
HTML = (DOCS / "games.html").read_text(encoding="utf-8")


def test_every_video_has_what_the_page_shows():
    assert LIST["base"].startswith("https://huggingface.co/datasets/ruslanmv/")
    numbers = [v["number"] for v in LIST["videos"]]
    assert len(numbers) == len(set(numbers))
    for v in LIST["videos"]:
        assert re.fullmatch(r"howto-\d+[a-z]?-[a-z0-9-]+", v["folder"])
        assert re.fullmatch(r"\d+:\d\d", v["duration"])
        assert v["title"] and v["text"]
        for key in ("wide_sha256", "phone_sha256"):
            assert re.fullmatch(r"[0-9a-f]{64}", v[key])


def test_the_videos_are_inside_the_library_and_not_a_row_of_their_own():
    library = HTML.split('<section id="library">', 1)[1].split("</section>", 1)[0]
    assert (
        '<div id="howto" role="region" aria-label="How to videos" hidden></div>'
        in library
    )
    assert 'data-f="howto" aria-pressed="false" hidden>How to</button>' in library
    assert HTML.count('id="howto"') == 1 and '<section id="howto"' not in HTML


def test_they_are_hidden_until_there_is_a_video_and_load_it_only_after_a_click():
    assert 'src="games/howto.js"' in HTML and "howto-2-" not in HTML
    assert "innerHTML" not in JS  # text from the list is never read as HTML
    before_click = JS.split("fetch(", 1)[1]
    assert "createElement" not in before_click and ".mp4" not in before_click
    # captions can be switched on; the videos already show the words, so they are not on twice
    assert 'kind: "captions"' in JS and "default: true" not in JS


def test_honestly_tested_is_a_separate_video_filter():
    library = HTML.split('<section id="library">', 1)[1].split('id="readyShelf"', 1)[0]
    assert 'data-f="honestly-tested"' in library
    assert 'id="honestly-tested" role="region"' in library
    assert 'location.hash === "#" + panel.id' in JS
    assert "Videos only." in JS and "data-store" not in JS
    episodes = LIST["tested"]["episodes"]
    assert {v["folder"] for v in episodes} == {
        "howto-honestly-tested-" + game
        for game in ("foobillard", "crafter", "minigrid")
    }
    assert len(episodes) == 3
    for v in episodes:
        assert v["title"] and v["hook"] and len(set(v["shorts"])) == 2


def test_honestly_tested_selects_each_approved_cut_and_its_own_captions():
    assert LIST["tested"]["revision"] == "d46711f9837a24c47cce0b7ac43b51e7e62c213a"
    assert '"/tutorials/" + v.folder' in JS
    for label, video, track in (
        ("Episode", "tutorial-16x9", "captions-en"),
        ("Short 1", "tutorial-9x16", "captions-short-en"),
        ("Short 2", "tutorial-9x16-2", "captions-short-2-en"),
    ):
        assert f'["{label}", "{video}.mp4", "{track}.vtt"]' in JS
    assert "button.onclick = () => watch(" in JS  # no device-based cut substitution
