"""Publishing guardrail: only distribution-eligible games can be published; the app's capabilities are untouched."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / "devtools" / "next_games"),
    str(ROOT / "devtools" / "claude_connector"),
]


def test_every_game_has_a_category_and_franchise_ip_is_separate():
    import plan_100
    import rights

    rows = plan_100.build()
    cats = {r["title"]: rights.rights_for(r) for r in rows}
    assert all(c["category"] in rights.CATEGORIES for c in cats.values())
    p = cats["Pokemon Showdown (own server)"]
    assert p["category"] == "research_only" and p["software_license"].startswith("MIT")
    assert (
        p["franchise_ip"].startswith("third_party_protected")
        and p["public_screenshots"] is False
    )
    assert cats["Genshin Impact"]["category"] == "restricted"
    assert (
        cats["StarCraft II"]["category"] == "official_ai_license"
    )  # develop freely, publish with owner review
    assert cats["SuperTuxKart"]["category"] == "distribution_eligible"


def test_published_catalog_and_public_pages_only_hold_eligible_games():
    import public_roadmap
    import registry

    reg = registry.build()
    cat = {g["title"]: g["rights"]["category"] for g in reg["games"]}
    for title in registry.CATALOG:  # every model in the public Game Library
        assert cat[title] == "distribution_eligible", title
    doc = public_roadmap.build()
    ids = {g["game_id"]: g["rights"]["category"] for g in reg["games"]}
    assert all(ids[r["id"]] == "distribution_eligible" for r in doc["games"])


def test_video_handoff_keeps_research_only_games_out_of_ready():
    d = json.loads(
        (ROOT / "docs" / "video-handoff" / "ready.json").read_text(encoding="utf-8")
    )
    assert all(r.get("rights") == "distribution_eligible" for r in d["ready"])
    assert any(r["id"] == "starcraft2" for r in d.get("needs_review", []))


def test_model_publish_refuses_games_that_are_not_eligible():
    import pytest
    import server

    assert (
        server._publish_rights_check("SuperTuxKart")["category"]
        == "distribution_eligible"
    )
    for game in (
        "Pokemon Showdown (own server)",
        "StarCraft II",
        "Genshin Impact",
        "Some Unknown Game",
    ):
        with pytest.raises(server.ToolError):
            server._publish_rights_check(game)


def test_guardrail_does_not_touch_the_app():
    # the app (src/, modelhub/, tauri-ui/) never imports the publishing rules: capabilities stay the same
    for base in ("src", "modelhub", "tauri-ui"):
        for f in (ROOT / base).rglob("*"):
            if f.suffix in (".py", ".js") and f.is_file():
                assert "next_games/rights" not in f.read_text(
                    errors="ignore"
                ) and "import rights" not in f.read_text(errors="ignore"), f
