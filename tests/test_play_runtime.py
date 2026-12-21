"""Play runtime (docs/play-runtime-design.md): 'runnable' is opt-in and needs PASS evidence; nothing else changes."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "devtools" / "model_store"))

from bot_mmorpg.plugins.ai_training import store  # noqa: E402


def test_every_existing_model_stays_watch():
    assert store.kind_of(None) == "watch"
    assert store.kind_of({"repo_id": "a/autoteach-x", "audience": "public"}) == "watch"
    assert store.kind_of({"kind": "something-else"}) == "watch"
    assert store.kind_of({"kind": "runnable"}) == "runnable"
    assert store.KINDS == ("watch", "runnable")


def _manifest(tmp_path, **kw):
    m = {
        "schema": "play-package.v1",
        "kind": "runnable",
        "evidence": {"verdict": "PASS"},
    }
    m.update(kw)
    f = tmp_path / "play_manifest.json"
    f.write_text(json.dumps(m))
    return f


@pytest.mark.parametrize(
    "kw, ok",
    [
        ({}, True),
        ({"evidence": {"verdict": "FAIL"}}, False),
        ({"schema": "something"}, False),
        ({"kind": "watch"}, False),
    ],
)
def test_runnable_needs_a_passed_play_package(tmp_path, monkeypatch, kw, ok):
    import admin
    import huggingface_hub

    f = _manifest(tmp_path, **kw)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", lambda *a, **k: str(f))
    if ok:
        admin._check_play_package(None, "ruslanmv/autoteach-x-play", "rev")
    else:
        with pytest.raises(SystemExit):
            admin._check_play_package(None, "ruslanmv/autoteach-x-play", "rev")


def test_catalog_runnable_entries_are_marked():
    cat = json.loads((ROOT / "docs/games/catalog.json").read_text(encoding="utf-8"))
    games = cat.get("games", cat)
    run = [g for g in games if g.get("kind") == "runnable"]
    assert run, "at least the CarRacing play package"
    for g in run:
        assert g["badge"].startswith("🎮"), g["id"]
    html = (ROOT / "docs/games.html").read_text(encoding="utf-8")
    assert 'id="runShelf"' in html and 'data-store="carracing-play"' in html
