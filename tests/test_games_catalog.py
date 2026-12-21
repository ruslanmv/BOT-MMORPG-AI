"""Game Library store pages: catalog data, the sync tool and the renderer's safety rules."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "games"))
CATALOG = json.loads(
    (ROOT / "docs" / "games" / "catalog.json").read_text(encoding="utf-8")
)
HTML = (ROOT / "docs" / "games.html").read_text(encoding="utf-8")
JS = (ROOT / "docs" / "games" / "store.js").read_text(encoding="utf-8")


def test_every_store_game_has_the_store_fields_and_a_library_card():
    assert CATALOG["schema"] == "games-catalog.v1"
    for g in CATALOG["games"]:
        for key in (
            "id",
            "repo",
            "title",
            "pitch",
            "verdict",
            "facts",
            "tags",
            "links",
            "requirements",
            "media",
        ):
            assert g.get(key), (g.get("id"), key)
        assert 4 <= len(g["facts"]) <= 5
        assert g["links"]["ai"] == f"https://huggingface.co/{g['repo']}"
        assert f'data-store="{g["id"]}"' in HTML and f'href="#game={g["id"]}"' in HTML
        # media is either the published tutorial or a real file (no placeholders)
        for m in g["media"]:
            assert m["kind"] in ("tutorial", "short") or m.get("src")
            if m.get("local"):
                assert (ROOT / "docs" / m["src"]).exists(), m["src"]


def test_verdicts_quote_the_model_cards():
    by = {g["id"]: g for g in CATALOG["games"]}
    assert (
        by["supertuxkart"]["verdict"]["headline"] == "72% right"
    )  # card: 1283/1782 (72 %)
    fg = by["flightgear"]["verdict"]
    assert (
        fg["headline"] == "92% right" and "391 of 427" in fg["detail"]
    )  # card: 391/427 (92 %)


def test_sync_builds_the_tutorial_block_and_refuses_unapproved_or_missing_files():
    import sync_catalog as sc

    tj = {
        "schema": "library-tutorial.v1",
        "captions": {"path": "tutorials/x/captions-en.srt"},
        "thumbnail": "tutorials/x/thumbnail.jpg",
        "made_with": "AI Video Studio",
        "disclosure": "AI voice",
        "videos": [
            {"path": "tutorials/x/tutorial-16x9.mp4", "sha256": "a" * 64, "title": "T",
             "chapters": [{"t": 0, "title": "Start"}, {"t": 61, "title": "Next"}],
             "approval": {"decision": "owner_approved_editorial"}},
            {"path": "tutorials/x/tutorial-9x16.mp4", "sha256": "b" * 64, "title": "T", "chapters": None},
        ],
    }  # fmt: skip
    b = sc.tutorial_block(tj, exists=lambda u: True, duration=lambda u: 158.0)
    assert (
        b["duration"] == "2:38" and b["captions_vtt"] == "tutorials/x/captions-en.vtt"
    )
    assert b["chapters"] == [[0, "Start"], [61, "Next"]] and b["short"].endswith(
        "9x16.mp4"
    )
    assert (
        sc.tutorial_block(None, exists=lambda u: True, duration=lambda u: 1.0) is None
    )
    with pytest.raises(SystemExit):
        sc.tutorial_block(
            tj, exists=lambda u: not u.endswith(".vtt"), duration=lambda u: 1.0
        )
    unapproved = json.loads(json.dumps(tj))
    unapproved["videos"][0]["approval"] = {"decision": "pending"}
    with pytest.raises(SystemExit):
        sc.tutorial_block(unapproved, exists=lambda u: True, duration=lambda u: 1.0)


def test_renderer_is_safe_and_respects_motion_and_data_saver():
    assert ".innerHTML" not in JS and "textContent" in JS
    assert "prefers-reduced-motion: reduce" in JS and "saveData" in JS
    assert (
        "IntersectionObserver" in JS and "video.muted && !video.dataset.started" in JS
    )
    assert 'kind: "captions"' in JS and "crossorigin" in JS
    # the static SuperTuxKart block stays as the no-JavaScript fallback
    assert (
        'id="stkStore"' in HTML
        and '<script src="games/store.js" defer></script>' in HTML
    )
    assert re.search(r'"stkStore" : "store-" \+ g\.id', JS)


def test_released_models_join_the_catalog_with_their_videos():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sync_catalog", ROOT / "devtools" / "games" / "sync_catalog.py"
    )
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    base = {"schema": "games-catalog.v1", "games": [
        {"id": "old", "repo": "ruslanmv/autoteach-old", "audience": "dev", "cover": "images/old.jpg",
         "media": [{"kind": "test", "src": "videos/old.mp4", "local": True}]},
        {"id": "gone", "repo": "ruslanmv/autoteach-gone", "audience": "dev", "media": []},
    ]}  # fmt: skip
    approved = [{"repo_id": "ruslanmv/autoteach-old", "audience": "public"},
                {"repo_id": "ruslanmv/autoteach-new-game", "audience": "dev"}]  # fmt: skip
    on_hub = {sc.BASE + "showcase/autoteach-old.mp4", sc.BASE + "autoteach-old.mp4",
              sc.BASE + "showcase/autoteach-new-game.mp4"}  # fmt: skip
    out = sc.sync_released(base, approved, lambda u: u in on_hub)
    by = {g["id"]: g for g in out["games"]}
    assert (
        by["old"]["audience"] == "public" and by["old"]["listed"]
    )  # audience follows the list
    assert [m["kind"] for m in by["old"]["media"]] == [
        "showcase",
        "evidence",
        "test",
    ]  # local kept
    new = by["new-game"]  # a newly approved model shows up at once, flagged for review
    assert (
        new["needs_review"]
        and new["listed"]
        and new["media"][0]["src"] == "showcase/autoteach-new-game.mp4"
    )
    assert new["links"]["ai"] == "https://huggingface.co/ruslanmv/autoteach-new-game"
    assert by["gone"]["listed"] is False  # withdrawn: hidden, not deleted
    assert out["games"][0]["id"] == "old"  # public first, hidden last
    assert out["games"][-1]["id"] == "gone"


def test_every_catalog_game_has_a_cover_and_video():
    for g in CATALOG["games"]:
        if g.get("listed", True):
            assert g.get("cover"), g["id"]
            assert any(m.get("src") for m in g["media"]), g["id"]
