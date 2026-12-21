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


def _package(
    root, name, *, verdict="PASS", approved=True, kind="runnable", game="carracing"
):
    d = root / "premium" / "store" / name
    d.mkdir(parents=True)
    (d / "play_manifest.json").write_text(
        json.dumps(
            {
                "schema": "play-package.v1",
                "kind": "runnable",
                "game_id": game,
                "controller": {"kind": "hybrid"},
                "evidence": {"verdict": verdict, "metric": "m"},
            }
        )  # fmt: skip
    )
    (d / "store_source.json").write_text(
        json.dumps({"repo_id": f"r/{name}", "approved": approved, "kind": kind})
    )
    return d


def test_only_passed_approved_runnable_packages_can_play(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages as pk

    _package(tmp_path, "ok")
    _package(tmp_path, "failed", verdict="FAIL")
    _package(tmp_path, "community", approved=False, kind="watch")
    _package(tmp_path, "notallowed", game="gta_v")
    w = tmp_path / "premium" / "store" / "watchmodel"
    w.mkdir()
    (w / "store_source.json").write_text(
        json.dumps({"repo_id": "r/w", "approved": True})
    )
    monkeypatch.setitem(
        pk.PLAYERS, "carracing", (lambda: (True, ""), pk.PLAYERS["carracing"][1])
    )
    rows = {r["folder"]: r for r in pk.scan(tmp_path)}
    assert "watchmodel" not in rows  # watch models are untouched
    assert rows["ok"]["playable"] is True
    assert "did not pass" in rows["failed"]["reason"] and not rows["failed"]["playable"]
    assert "approved list" in rows["community"]["reason"]
    assert "allowlist" in rows["notallowed"]["reason"]


def test_missing_game_says_install_first(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages as pk

    _package(tmp_path, "ok")
    monkeypatch.setitem(
        pk.PLAYERS,
        "carracing",
        (lambda: (False, "install the game first"), pk.PLAYERS["carracing"][1]),
    )
    (row,) = pk.scan(tmp_path)
    assert row["playable"] is False and "install the game first" in row["reason"]


def test_register_installed_adds_a_play_policy_and_route_lists_it(
    tmp_path, monkeypatch
):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import packages as pk
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    _package(tmp_path, "ok")
    monkeypatch.setitem(
        pk.PLAYERS, "carracing", (lambda: (True, ""), pk.PLAYERS["carracing"][1])
    )
    m = PlayManager(tmp_path)
    app = FastAPI()
    app.include_router(make_play_router(expected_token="t", manager=m,
                                        packages=lambda: pk.register_installed(m, tmp_path)), prefix="/premium")  # fmt: skip
    c = TestClient(app)
    r = c.get("/premium/play/packages", headers={"x-auth-token": "t"}).json()
    assert r["packages"][0]["playable"] is True
    assert [p["policy_id"] for p in m.policies()] == ["store:ok"]
    assert c.post("/premium/play/start", json={"policy_id": "store:ok", "online": True},
                  headers={"x-auth-token": "t"}).status_code == 409  # online play is never automated  # fmt: skip
    assert (
        c.post("/premium/play/start", json={"policy_id": "store:ok"}).status_code == 401
    )  # control needs a token


def test_model_store_ui_has_play_and_stop_for_runnable_only():
    js = (ROOT / "tauri-ui/js/modelstore.js").read_text(encoding="utf-8")
    assert (
        '"/premium/play/start"' in js
        and '"/premium/play/stop"' in js
        and '"/premium/play/packages"' in js
    )
    assert '["runnable", "🎮 Runnable"]' in js
    assert (
        'm.kind !== "runnable"' in js
    )  # ▶ Play only for runnable models; watch models keep "Try it"
    assert (
        "catch (_) { st.play = new Map(); }" in js
    )  # an older sidecar without Play changes nothing


def test_generic_package_builder_checks_required_fields(tmp_path):
    sys.path.insert(0, str(ROOT / "devtools" / "play"))
    import package as pkg

    kw = dict(bundle=None, game_id="g", game="G", controller_kind="scripted", controller_note="bot",
              metric="m", pass_rule="r", verdict="PASS", results={"player": {"1": 0.9}, "random": {"1": 0.1}},
              seeds=[1], logs_dir=None, observation={}, action_space=[], safety={}, rerun="run it",
              requirements={})  # fmt: skip
    m = pkg.build_package(tmp_path / "ok", **kw)
    assert m["evidence"]["means"] == {"player": 0.9, "random": 0.1}
    assert pkg.validate_manifest(m) == []
    with pytest.raises(ValueError):
        pkg.build_package(
            tmp_path / "bad", **{**kw, "results": {"player": {"1": 0.9}}}
        )  # no baseline
    with pytest.raises(ValueError):
        pkg.build_package(tmp_path / "bad2", **{**kw, "controller_kind": "magic"})
    for real in ("carracing", "flightgear"):
        p = ROOT / ".dev-data" / "play" / real / "package" / "play_manifest.json"
        if p.exists():  # the published packages satisfy the same check
            assert pkg.validate_manifest(json.loads(p.read_text())) == [], real
