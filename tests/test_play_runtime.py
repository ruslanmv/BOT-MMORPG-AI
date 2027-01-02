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
        (lambda: (False, pk.GET_FIRST), pk.PLAYERS["carracing"][1]),
    )
    (row,) = pk.scan(tmp_path)
    assert row["playable"] is False and "Get the game first" in row["reason"]
    assert row["install"]["how"] == "site" and row["install"]["url"].startswith(
        "https://"
    )  # 🌐 Game website (the app never installs games)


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


def test_miniworld_and_flightgear_have_players_and_install_paths():
    from bot_mmorpg.plugins.gameplay import packages as pk

    assert {"carracing", "miniworld", "flightgear"} <= set(pk.PLAYERS)
    assert not any(
        "pip" in g for g in pk.GAMES.values()
    )  # the app never installs games
    assert pk.GAMES["flightgear"]["site"].startswith(
        "https://www.flightgear.org/"
    )  # downloaded by the player


def test_every_game_links_its_official_page():
    from bot_mmorpg.plugins.gameplay import packages as pk

    assert all(g["site"].startswith("https://") for g in pk.GAMES.values())


def test_flightgear_missing_offers_the_official_site(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages as pk

    _package(tmp_path, "fg", game="flightgear")
    monkeypatch.setitem(
        pk.PLAYERS,
        "flightgear",
        (lambda: (False, pk.GET_FIRST), pk.PLAYERS["flightgear"][1]),
    )
    (row,) = pk.scan(tmp_path)
    assert row["install"]["how"] == "site" and "flightgear.org" in row["install"]["url"]


def test_unknown_game_says_coming_soon(tmp_path):
    from bot_mmorpg.plugins.gameplay import packages as pk

    _package(tmp_path, "ll", game="lunarlander")
    (row,) = pk.scan(tmp_path)
    assert row["reason"] == pk.COMING_SOON and row["install"] is None


def test_download_button_stays_and_tells_the_next_step():
    js = (ROOT / "tauri-ui/js/modelstore.js").read_text(encoding="utf-8")
    assert '"Download")' in js  # the same Download button as in the tutorial videos
    assert "afterRunnableDownload(m, updated)" in js and "✓ AI downloaded." in js


def test_the_app_never_installs_games():
    """Owner, 2026-12-21: no install button, no install route, no install code in the app."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import packages as pk
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    assert not hasattr(pk, "start_install")
    app = FastAPI()
    app.include_router(
        make_play_router(expected_token="t", manager=PlayManager(ROOT / ".nope")),
        prefix="/premium",
    )
    r = TestClient(app).post(
        "/premium/play/install",
        json={"game_id": "miniworld"},
        headers={"x-auth-token": "t"},
    )
    assert r.status_code in (404, 405)
    rs = (ROOT / "src-tauri/src/main.rs").read_text(encoding="utf-8")
    assert '("POST", ["play", "install"])' not in rs
    assert 'assert!(!premium_route_allowed("POST", "/premium/play/install"));' in rs
    js = (ROOT / "tauri-ui/js/modelstore.js").read_text(encoding="utf-8")
    assert (
        "/premium/play/install" not in js
        and "Install it for me" not in js
        and "📥 Install game" not in js
    )


def test_model_store_ui_is_simple_download_then_play():
    js = (ROOT / "tauri-ui/js/modelstore.js").read_text(encoding="utf-8")
    assert (
        "function renderNeedGame()" in js
        and "🎮 You need the game first" in js
        and "🌐 Game website ↗" in js
    )
    assert "Download one, then press ▶ Play." in js


def _installer():
    sys.path.insert(0, str(ROOT / "devtools" / "play"))
    import install_game

    return install_game


def test_dev_installer_is_authorized_only_and_audited(tmp_path):
    ig = _installer()
    repo = tmp_path / "repo"
    repo.mkdir()
    games = tmp_path / "games"
    with pytest.raises(ig.Refused):  # not a git checkout
        ig.install("miniworld", repo=repo, games_dir=games, env={"BOTMMO_DEV": "1"})
    (repo / ".git").mkdir()
    with pytest.raises(ig.Refused):  # BOTMMO_DEV missing
        ig.install("miniworld", repo=repo, games_dir=games, env={})
    with pytest.raises(
        ig.Refused
    ):  # no automatic installer (not a ban: installed by hand)
        ig.install(
            "some_store_game", repo=repo, games_dir=games, env={"BOTMMO_DEV": "1"}
        )
    log = [
        json.loads(x) for x in (games / "install-audit.jsonl").read_text().splitlines()
    ]
    assert [x["result"] for x in log] == ["refused", "refused", "refused"]


def test_dev_installer_uses_an_isolated_folder_and_pinned_versions(tmp_path):
    ig = _installer()
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    games = tmp_path / "games"
    ran = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    out = ig.install("miniworld", repo=repo, games_dir=games, env={"BOTMMO_DEV": "1"},
                     runner=lambda cmd, **kw: (ran.append(cmd), R)[1])  # fmt: skip
    assert out["result"] == "installed" and out["venv"] == str(
        games / "miniworld" / "venv"
    )
    assert all(
        "==" in p for p in ig.APPROVED["miniworld"]["pip"]
    )  # exact versions only
    assert all(
        sys.executable not in " ".join(c[:1]) or "venv" in " ".join(c) for c in ran
    )
    assert not any(
        "--python" in c and str(games) not in " ".join(c) for c in ran
    )  # never the app's Python
    fg = ig.install(
        "flightgear",
        repo=repo,
        games_dir=games,
        env={"BOTMMO_DEV": "1"},
        runner=lambda *a, **k: R,
    )
    assert (
        fg["result"] == "manual" and not fg["steps"]
    )  # system programs: instructions only


def test_carracing_smooth_package_turns_the_wheel_gently_and_v1_is_unchanged(
    monkeypatch,
):
    """v2 packages carry controller.smooth_steering; the app must drive them exactly as they were tested."""
    torch = pytest.importorskip("torch")
    np = pytest.importorskip("numpy")
    from bot_mmorpg.plugins.ai_training import export as ex
    from bot_mmorpg.plugins.gameplay.adapter import Observation
    from bot_mmorpg.plugins.gameplay.games import carracing

    class Model(torch.nn.Module):
        def forward(self, x):
            return torch.tensor([[0.0, 0.0, 9.0]])  # sure of "right"

    man = {
        "label_schema": {"classes": ["left", "straight", "right"]},
        "preprocessing": {"input_shape": [84, 96, 3]},
    }
    monkeypatch.setattr(ex, "load_bundle", lambda folder: (Model(), man))
    v1 = {"action_space": [{"steer_classes": {"left": -0.4, "straight": 0.0, "right": 0.4}}],
          "controller": {"kind": "hybrid", "note": ""}}  # fmt: skip
    v2 = {
        **v1,
        "controller": {
            **v1["controller"],
            "smooth_steering": {"previous_weight": 0.7, "max_step": 0.05},
        },
    }
    obs = Observation(0, 0.0, np.zeros((84, 96, 3), dtype="uint8"), {"speed": 10.0})
    assert carracing.make_policy(None, v1)(None)(obs)["steer"] == 0.4
    drive = carracing.make_policy(None, v2)(None)
    steers = [drive(obs)["steer"] for _ in range(60)]
    assert steers[0] == pytest.approx(0.05)
    assert max(b - a for a, b in zip([0.0, *steers], steers)) <= 0.05 + 1e-9
    assert steers[-1] == pytest.approx(0.4, abs=0.01)
    # every game starts with the wheel straight
    assert carracing.make_policy(None, v2)(None)(obs)["steer"] == pytest.approx(0.05)
