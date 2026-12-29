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
