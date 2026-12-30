"""Game Scout v2: statuses come from evidence, and the public roadmap leaks nothing internal."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NG = ROOT / "devtools" / "next_games"
sys.path.insert(0, str(NG))


def test_registry_statuses_are_valid_and_failures_never_pass(tmp_path, monkeypatch):
    import registry

    reg = registry.build()
    assert reg["schema"] == "game-scout.v2" and len(reg["games"]) == 100
    ids = [g["game_id"] for g in reg["games"]]
    assert len(ids) == len(set(ids))
    by = {g["title"]: g for g in reg["games"]}
    for g in reg["games"]:
        assert g["development"]["stage"] in registry.DEV
        assert g["evaluation"]["status"] in registry.EVAL
        assert g["media"]["status"] in registry.MEDIA
        assert g["release"]["status"] in registry.RELEASE
        assert g["release"]["estimated_date"] is None  # no unconfirmed dates
    assert by["Warzone 2100"]["evaluation"]["status"] == "FAILED"
    assert by["StarCraft II"]["evaluation"]["status"] == "PASSED"
    assert by["SuperTuxKart"]["release"]["status"] == "PUBLISHED"
    c = reg["counters"]
    assert c["passed_evaluation"] == sum(
        g["evaluation"]["status"] == "PASSED" for g in reg["games"]
    )


def test_stale_activity_is_never_shown_as_active(tmp_path, monkeypatch):
    import registry

    act = {"active": {"xonotic": {"task": "old job", "job": "x1", "stage": "TRAINING", "started": "2020-01-01T00:00Z",
                                  "heartbeat": "2020-01-01T00:00Z"}}, "history": []}  # fmt: skip
    real = registry.load

    def fake_load(p, default):
        return act if Path(p).name == "activity.json" else real(p, default)

    monkeypatch.setattr(registry, "load", fake_load)
    reg = registry.build()
    x = next(g for g in reg["games"] if g["game_id"] == "xonotic")
    assert (
        x["development"]["active_job"] is None
        and x["development"]["stage"] != "TRAINING"
    )
    assert reg["counters"]["training"] == 0


def test_public_roadmap_uses_only_allowlisted_safe_content():
    import public_roadmap

    doc = public_roadmap.build()
    html = public_roadmap.page(doc)
    blob = html + json.dumps(doc)
    for bad in (
        "docs/",
        ".dev-data",
        "/home/",
        "token",
        ".jsonl",
        "activity",
        "research only",
        "wikimedia",
        "heartbeat",
    ):
        assert bad not in blob, bad
    urls = set(re.findall(r"https?://[^\"' <>)]+", blob))
    assert urls <= {public_roadmap.LIBRARY}, urls
    for r in doc["games"]:
        assert set(r) == set(public_roadmap.PUBLIC_FIELDS)
        assert r["image"] is None or r["image"].startswith("img/")
        assert "watch only" not in r["title"] and r["title"] not in (
            "Grand Theft Auto V (Story Mode)",
            "Genshin Impact",
        )
    assert "Draft for review" in html


def test_mission_control_page_builds_from_registry():
    import mission
    import registry

    html = mission.page(registry.build())
    assert (
        'id="data"' in html
        and "mission.js" in html
        and "</script><script" not in html.split('id="data"')[1].split("</script>")[0]
    )


def test_website_roadmap_is_safe_and_home_page_only_gains_one_section():
    import public_roadmap

    doc = public_roadmap.build()
    site = public_roadmap.site_page(doc)
    for bad in (
        "docs/",
        ".dev-data",
        "/home/",
        "token",
        ".jsonl",
        "research only",
        "wikimedia",
        "heartbeat",
        "Draft",
    ):
        assert bad not in site, bad
    urls = set(re.findall(r"https?://[^\"' <>)]+", site))
    assert urls <= {"https://github.com/ruslanmv/BOT-MMORPG-AI/releases", "https://github.com/ruslanmv/BOT-MMORPG-AI",
                    "https://ruslanmv.com/BOT-MMORPG-AI/roadmap.html", "https://ruslanmv.com/BOT-MMORPG-AI/images/brand/share.jpg",
                    "http://www.w3.org/2000/svg"}, urls  # fmt: skip
    for r in doc["games"]:
        if r["image"]:
            assert (ROOT / "docs" / "images" / "roadmap" / r["image"][4:]).exists()
    home = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert home.count(public_roadmap.START) == 1 and home.count(public_roadmap.END) == 1
    assert 'href="roadmap.html"' in home and '<section id="library">' in home
    assert 'href="roadmap.html"' in (ROOT / "docs" / "games.html").read_text(
        encoding="utf-8"
    )


def test_planned_games_page_keeps_its_art_by_title_when_rebuilt():
    import re

    import public_roadmap
    import roadmap_site

    doc = public_roadmap.build()
    page = roadmap_site.planned_page(doc)
    cards = re.findall(r'src="images/planned/([^"]+)".*?<h3>(.*?)</h3>', page)
    planned = [
        r for r in roadmap_site.games_of(doc) if r["section"] == "planned"
    ]  # gets shorter with every finished game
    assert len(cards) == page.count("<article") == len(planned) > 0
    for art, title in cards:
        assert art == re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + ".jpg"
        assert (ROOT / "docs" / "images" / "planned" / art).exists()
    turned = {**doc, "games": doc["games"][::-1]}
    again = roadmap_site.planned_page(turned)
    pair = r'src="images/planned/([^"]+)".*?<h3>(.*?)</h3>'
    assert sorted(re.findall(pair, again)) == sorted(cards)
    assert "Original concept art" in page
    roadmap = public_roadmap.site_page(doc)
    assert 'href="planned.html"' in roadmap and roadmap.count("poster art") == 13


def test_rebuilding_the_home_page_keeps_its_buttons():
    import public_roadmap

    section = public_roadmap.home_section(public_roadmap.build())
    assert 'href="roadmap.html"' in section and 'href="benchmarks.html"' in section
    home = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert section in home  # the page on disk is what a rebuild gives
