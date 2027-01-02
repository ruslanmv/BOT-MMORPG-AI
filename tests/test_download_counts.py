"""Download counts (owner, 2027-01-02): real numbers, nothing about the player, nothing saved in Git."""

import json
from pathlib import Path

from bot_mmorpg.plugins.ai_training import store
from devtools.stats import downloads as d

ROOT = Path(__file__).resolve().parents[1]


def test_counting_asks_the_newest_version_and_never_fails():
    asked = []
    store.count_download("a/b", lambda url, n: asked.append(url) or b"{}")
    assert asked == ["https://huggingface.co/a/b/resolve/main/config.json"]

    def broken(url, n):
        raise store.StoreError("no internet")

    store.count_download("a/b", broken)


def test_the_mark_is_not_taken_for_another_kind_of_model():
    about = json.loads(d.mark_file("ruslanmv/autoteach-x"))
    assert about["name"] == "autoteach-x"
    assert not {"model_type", "architectures", "library_name"} & set(about)


def test_totals_leave_out_private_ais_and_other_files():
    def get(url):
        if "api.github.com" in url:
            exe = {"name": "x-setup.exe", "download_count": 5}
            return [
                {
                    "tag_name": "v1",
                    "assets": [exe, {"name": "x.zip", "download_count": 9}],
                }
            ]
        if "/models" in url:
            return [
                {"id": "ruslanmv/autoteach-a", "downloadsAllTime": 3, "private": False},
                {"id": "ruslanmv/autoteach-b", "downloadsAllTime": 7, "private": True},
            ]
        return {"downloadsAllTime": 11}

    line = d.now_line(get)
    assert line["app"] == {"v1": 5} and line["ai"] == {"autoteach-a": 3}


def test_one_line_a_day_and_a_report_of_what_is_new():
    def day(n, app, ai):
        return {
            "day": f"2027-01-{n:02}",
            "app": {"v1": app},
            "ai": {"autoteach-a": ai},
            "videos": 0,
        }

    lines = []
    assert d.add(lines, day(1, 10, 0)) and not d.add(lines, day(1, 99, 9))
    d.add(lines, day(5, 15, 1))
    d.add(lines, day(12, 40, 4))
    text = d.report(lines, 7)
    assert text.startswith("2027-01-05 to 2027-01-12")
    assert "App: 40 downloads in all, 25 new" in text and "autoteach-a: 3 new" in text


def test_the_numbers_are_shown_and_stay_out_of_git():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "github/downloads/ruslanmv/BOT-MMORPG-AI/total" in readme
    home = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'id="downloads" hidden' in home and "downloads.js" in home
    assert d.REPO.endswith("-backups")


def test_the_game_list_scripts_name_the_text_format():
    """Windows reads files as cp1252 unless told otherwise; one sign in a game's title stopped four tests there."""
    for folder in ("next_games", "games", "video_handoff"):
        for f in (ROOT / "devtools" / folder).glob("*.py"):
            assert ".read_text()" not in f.read_text(encoding="utf-8"), f
