"""Runnable bot packages (hand-written bots, no weights): build, store download checks, ▶ Play box, approval list.

Owner 2026-12-23: "bots count" toward the 100 playable models. A bot package ships frozen bot code (bot.zip) + its
play manifest; the app downloads and checks it (fingerprint, approved list, safe unzip) and never runs the code.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

from bot_mmorpg.plugins.ai_training import signing, store
from bot_mmorpg.plugins.gameplay import packages as pk

REPO = Path(__file__).resolve().parents[1]
SHA = "b" * 40
BOT = "ruslanmv/autoteach-connectx-bot"


def _bot_package_module():
    sys.path.insert(0, str(REPO / "devtools" / "play"))
    spec = importlib.util.spec_from_file_location(
        "bot_package", REPO / "devtools" / "play" / "bot_package.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    bp = _bot_package_module()
    out = tmp_path_factory.mktemp("bots")
    res = {i: bp.build(i, out) for i in ("connectx", "hungry-geese", "planet-wars")}
    return bp, out, res


def test_packages_count_wins_from_the_final_files_and_match_the_docs(built):
    bp, out, res = built
    assert res["connectx"]["wins"] == {"negamax": "99/100", "random": "100/100"}
    assert res["hungry-geese"]["wins"] == {"greedy": "141/200", "random": "200/200"}
    assert res["planet-wars"]["wins"] == {
        "nearest_enemy": "98/100",
        "random": "100/100",
    }
    # thresholds are the ones written in each task doc before its final test
    assert bp.BOTS["connectx"]["rule"] == {"negamax": 0.80, "random": 0.95}
    assert bp.BOTS["hungry-geese"]["rule"] == {"greedy": 0.50, "random": 0.90}
    assert bp.BOTS["planet-wars"]["rule"] == {"nearest_enemy": 0.90, "random": 0.95}
    for r in res.values():
        d = Path(r["out"])
        man = json.loads((d / "play_manifest.json").read_text())
        assert man["package"] == "bot" and man["controller"]["kind"] == "scripted"
        assert man["evidence"]["verdict"] == "PASS" and not bp.validate_manifest(man)
        assert (
            hashlib.sha256((d / "bot.zip").read_bytes()).hexdigest()
            == man["bot"]["sha256"]
        )
        assert (
            "dev-test-world" in (d / "README.md").read_text()
        )  # not good-looking: test world (owner rule)
        assert not (d / "model.pth").exists()


def test_a_changed_bot_is_not_packaged(built, monkeypatch, tmp_path):
    bp, _out, _res = built
    monkeypatch.setitem(bp.BOTS["connectx"], "frozen", "0" * 16)
    with pytest.raises(SystemExit, match="changed since its final test"):
        bp.build("connectx", tmp_path)


def hub_entry(files):
    return {"id": BOT, "tags": ["bot-mmorpg-ai"], "private": False, "sha": SHA, "downloads": 0, "likes": 0,
            "lastModified": "2026-12-23T10:00:00.000Z", "siblings": [{"rfilename": f, "size": 99} for f in files],
            "cardData": {"license": "apache-2.0", "title": "ConnectX bot", "score": "won 99/100"}}  # fmt: skip


class Hub:
    def __init__(self, folder: Path, approved=(), zip_bytes=None):
        self.folder, self.zip_bytes = folder, zip_bytes
        self.doc = {"models": list(approved)}
        self.files = ("README.md", "play_manifest.json", "bot.zip")

    def __call__(self, url, max_bytes):
        if url == store.APPROVED_URL:
            return json.dumps(self.doc).encode()
        if url.startswith("https://huggingface.co/api/models/"):
            return json.dumps(hub_entry(self.files)).encode()
        if url.startswith("https://huggingface.co/api/models?"):
            return json.dumps([hub_entry(self.files)]).encode()
        rest = url.split("/resolve/", 1)[1]
        assert rest.startswith(SHA + "/"), "downloads must pin the exact revision"
        name = rest.split("/", 1)[1]
        if name == "bot.zip" and self.zip_bytes is not None:
            return self.zip_bytes
        return (self.folder / name).read_bytes()


@pytest.fixture()
def unsigned_ok(monkeypatch):
    monkeypatch.setattr(signing, "TRUSTED_KEYS", {})


def test_store_downloads_checks_and_unzips_an_approved_bot(
    built, tmp_path, unsigned_ok
):
    _bp, out, res = built
    folder = Path(res["connectx"]["out"])
    approved = [
        {
            "repo_id": BOT,
            "weights_sha256": res["connectx"]["bot_sha256"],
            "kind": "runnable",
            "audience": "dev",
        }
    ]
    hub = Hub(folder, approved)
    card = store.search("", fetch=hub, include_dev=True)[0]
    assert card["ready"] and card["package"] == "bot" and card["kind"] == "runnable"
    info = store.details(BOT, fetch=hub)
    assert (
        info["approved"]
        and info["test"]["metric"] == "win_rate"
        and info["test"]["candidate"] == 0.99
    )
    r = store.download(BOT, tmp_path, fetch=hub)
    assert (
        r["package"] == "bot"
        and r["approved"]
        and sorted(r["files"]) == ["bots.py", "duel.py"]
    )
    keep = tmp_path / "premium" / "store" / BOT.replace("/", "__")
    src = json.loads((keep / "store_source.json").read_text())
    assert (
        src["kind"] == "runnable"
        and src["package"] == "bot"
        and (keep / "bot" / "bots.py").is_file()
    )
    # nothing was registered as a trained model
    assert not (tmp_path / "trained_models").exists()
    with pytest.raises(store.StoreError, match="bot program"):
        store.try_image(BOT, tmp_path, b"x")
    # ▶ Play: a bot runs next to its game, never inside the app; the box links the game's page
    (row,) = pk.scan(tmp_path)
    assert row["playable"] is False and row["reason"] == pk.BOT_REASON
    assert row["install"]["how"] == "bot" and row["install"]["url"].startswith(
        "https://"
    )


def test_store_refuses_tampered_unsafe_and_unapproved_bots(
    built, tmp_path, unsigned_ok
):
    _bp, _out, res = built
    folder = Path(res["connectx"]["out"])
    good = res["connectx"]["bot_sha256"]
    approved = [{"repo_id": BOT, "weights_sha256": good, "kind": "runnable"}]
    tampered = (folder / "bot.zip").read_bytes() + b"x"
    with pytest.raises(store.StoreError, match="fingerprint"):
        store.download(BOT, tmp_path, fetch=Hub(folder, approved, zip_bytes=tampered))
    with pytest.raises(store.CommunityNotAccepted):
        store.download(BOT, tmp_path, fetch=Hub(folder, approved=[]))
    # a zip that tries to write outside its folder: even with a matching manifest hash it is refused
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../escape.py", "print('no')")
    raw = evil.read_bytes()
    man = json.loads((folder / "play_manifest.json").read_text())
    man["bot"]["sha256"] = hashlib.sha256(raw).hexdigest()
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "play_manifest.json").write_text(json.dumps(man))
    (bad / "bot.zip").write_bytes(raw)
    with pytest.raises(store.StoreError, match="unsafe"):
        store.download(BOT, tmp_path / "root", fetch=Hub(bad, [{"repo_id": BOT, "weights_sha256": man["bot"]["sha256"]}]),
                       accept_community=True)  # fmt: skip
    assert (
        not (tmp_path / "escape.py").exists()
        and not (tmp_path / "root" / "premium" / "escape.py").exists()
    )


def test_model_packages_are_unchanged_by_the_bot_path():
    assert store.REQUIRED == ("model.pth", "student_manifest.json")
    assert not store.is_bot_package(
        {"model.pth", "student_manifest.json", "play_manifest.json"}
    )
    assert store.is_bot_package({"bot.zip", "play_manifest.json", "README.md"})


def test_starcraft2_package_counts_by_difficulty_and_records_its_licence(tmp_path):
    bp = _bot_package_module()
    res = bp.build("starcraft2", tmp_path)
    assert res["wins"] == {
        "Hard": "24/24",
        "Medium": "24/24",
    }  # round 1 final test (docs/starcraft2-task.md)
    man = json.loads((Path(res["out"]) / "play_manifest.json").read_text())
    assert (
        man["rights"] == "official_ai_license"
    )  # published only after the owner reviews it
    assert man["requirements"]["pip"] == ["burnysc2"]
    connectx = bp.build("connectx", tmp_path)
    assert (
        json.loads((Path(connectx["out"]) / "play_manifest.json").read_text())["rights"]
        == "distribution_eligible"
    )


def test_compare_rule_counts_means_and_wins_per_policy():
    import bot_package as bp

    counted = bp.count_finals(bp.BOTS["0ad"])
    assert (
        counted["focus_retreat"]["mean"] == -0.7
        and counted["focus_retreat"]["wins"] == 2
    )
    assert counted["focus"]["wins"] == 1 and counted["idle"]["mean"] == -2.8
    assert bp.verdict(bp.BOTS["0ad"], counted) == "PASS"
    worse = {**counted, "focus": {**counted["focus"], "mean": 0.0}}
    assert (
        bp.verdict(bp.BOTS["0ad"], worse) == "FAIL"
    )  # must beat every baseline's mean


def test_score_rows_rule_needs_rooms_and_points_ratio():
    import bot_package as bp

    cfg = bp.BOTS["screeps"]
    c = bp.count_finals(cfg)["naive"]
    assert (c["wins"], c["games"], c["ratio"]) == (10, 10, 1.288)
    assert bp.verdict(cfg, {"naive": c}) == "PASS"
    assert (
        bp.verdict(cfg, {"naive": {**c, "ratio": 1.1}}) == "FAIL"
    )  # rooms alone are not enough


def test_life_ratio_is_part_of_the_neural_mmo_rule():
    import bot_package as bp

    cfg = bp.BOTS["neural-mmo"]
    c = bp.count_finals(cfg)
    assert (
        c["forager"]["wins"] == 40 and c["forager"]["games"] == 40
    )  # sides swapped: 20 seeds x 2
    assert c["forager"]["ratio"] == 1.691 and c["random"]["ratio"] >= 13
    assert bp.verdict(cfg, c) == "PASS"
    assert bp.verdict(cfg, {**c, "forager": {**c["forager"], "ratio": 1.2}}) == "FAIL"


def test_openttd_rule_counts_maps_beaten_and_mean_cash():
    import bot_package as bp

    cfg = bp.BOTS["openttd"]
    c = bp.count_finals(cfg)
    assert round(c["planner"]["mean"]) == 39381 and c["idle"]["beaten_by_ours"] == 9
    assert bp.verdict(cfg, c) == "PASS"
    assert (
        bp.verdict(cfg, {**c, "idle": {**c["idle"], "beaten_by_ours": 7}}) == "FAIL"
    )  # needs >= 8 maps


def test_football_rule_needs_easy_wins_and_a_positive_goal_difference_on_medium():
    import bot_package as bp

    cfg = bp.BOTS["gfootball"]
    c = bp.count_finals(cfg)
    assert c["easy"]["wins"] == 20 and c["easy"]["games"] == 20
    assert c["medium"]["goal_diff"] == 27 and c["medium"]["drawn"] == 6
    assert bp.verdict(cfg, c) == "PASS"
    assert (
        bp.verdict(cfg, {**c, "medium": {**c["medium"], "goal_diff": 0}}) == "FAIL"
    )  # level is not enough
    assert (
        bp.verdict(cfg, {**c, "easy": {**c["easy"], "share": 0.65}}) == "FAIL"
    )  # 13 of 20 is not enough
