"""Release decisions stay local and require evidence for the exact cut."""

import datetime as dt
import json

import pytest

from devtools.video_handoff import build_ready
from devtools.video_handoff import release_filter as release


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    title = "Crafter"
    game = {"title": title, "game_id": "crafter", "licence": "open"}
    game["rights"] = release.rights.rights_for(game)
    folder = tmp_path / "devtools/next_games"
    save(folder / "registry.json", {"games": [game]})
    save(folder / "rights.json", {title: game["rights"]})
    save(tmp_path / "devtools/bot_arena/tasks.json", {"tasks": []})
    model = {
        "id": "crafter-play",
        "repo": "ruslanmv/autoteach-crafter-play",
        "audience": "public",
        "verdict": {"headline": "Passed"},
    }
    save(tmp_path / "docs/games/catalog.json", {"games": [model]})
    source = {
        "id": "autoteach-crafter-play",
        "kind": "model",
        "hf_model": "https://huggingface.co/" + model["repo"],
        "audience": "public",
        "verdict": "Passed",
        "weights_sha256": "a" * 64,
        "hf_revision": "f" * 40,
        "rights": "distribution_eligible",
    }
    save(tmp_path / "docs/video-handoff/ready.json", {"ready": [source]})
    return tmp_path


def test_model_video_and_monetization_are_distinct():
    policy = release.rights.rights_for({"title": "test", "licence": "free"})
    policy["youtube_clearance"] = "pending_review"
    row = release._screen("test", policy=policy)
    assert row["model_eligible"] and not row["video_eligible"]
    policy.update(youtube_clearance="allowed", model_distribution="never")
    row = release._screen("test", policy=policy)
    assert row["video_eligible"] and not row["model_eligible"]
    assert not row["youtube_upload"] and not row["youtube_monetize"]


def test_only_exact_fresh_owner_review_allows_the_video(repo):
    video = repo / "cut.mp4"
    video.write_bytes(b"synthetic test digest")
    source = "autoteach-crafter-play"
    initial = release.game_report(repo=repo)[0]
    assert initial["studio_ready"] == [source] and not initial["youtube_upload"]
    today = dt.datetime.now(dt.timezone.utc).date()
    review = dict.fromkeys(release.CHECKS, True)
    review.update(
        game_id="crafter",
        source_id=source,
        source_sha256=initial["source_sha256"][source],
        video_sha256=release.file_hash(video),
        reviewed_on=today.isoformat(),
        expires_on=today.isoformat(),
        owner_decision_ref="test decision",
        rights_ref="test evidence",
    )

    def decision(**overrides):
        return release.game_report(
            repo=repo, review={**review, **overrides}, video=video
        )[0]

    assert decision()["youtube_upload"] and not decision()["youtube_monetize"]
    assert not decision(commercial_rights=True)["youtube_monetize"]
    assert decision(commercial_rights=True, owner_monetization_approved=True)[
        "youtube_monetize"
    ]
    for field in release.CHECKS:
        assert not decision(**{field: "false"})["youtube_upload"]
    for field in (
        "owner_decision_ref",
        "rights_ref",
        "source_id",
        "game_id",
        "source_sha256",
        "video_sha256",
    ):
        assert not decision(**{field: ""})["youtube_upload"]
    assert not decision(expires_on="2001-01-01")["youtube_upload"]
    assert not decision(reviewed_on="2099-12-31")["youtube_upload"]
    video.write_bytes(b"new cut")
    assert not decision()["youtube_upload"]
    handoff = repo / "docs/video-handoff/ready.json"
    changed = json.loads(handoff.read_text())
    changed["ready"][0]["hf_revision"] = "c" * 40
    save(handoff, changed)
    assert not decision(video_sha256=release.file_hash(video))["youtube_upload"]


def test_dev_evidence_is_never_public_and_unknowns_fail_closed(repo):
    path = repo / "docs/video-handoff/ready.json"
    cat = repo / "docs/games/catalog.json"
    for file in (path, cat):
        file.write_text(file.read_text().replace('"public"', '"dev"'))
    row = release.game_report(repo=repo)[0]
    assert row["evidence_only"] and not row["studio_ready"]
    assert not release.screen_game("unknown-game")["model_eligible"]
    (repo / "devtools/next_games/rights.json").unlink()
    row = release.game_report(repo=repo)[0]
    assert row["category"] == "unknown"
    assert not row["model_eligible"] and not row["video_eligible"]


def test_handoff_does_not_inherit_approval_or_capture_by_prefix(repo, monkeypatch):
    monkeypatch.setattr(build_ready, "REPO", repo)
    handoff = json.loads((repo / "docs/video-handoff/ready.json").read_text())
    model = handoff["ready"][0]
    sibling = dict(
        model, id=model["id"] + "-unknown", hf_model=model["hf_model"] + "-unknown"
    )
    monkeypatch.setattr(build_ready, "approved_models", lambda: [model, sibling])
    monkeypatch.setattr(
        build_ready, "pc_captures", lambda: [{"game": "craft"}, {"game": "crafter"}]
    )
    result = build_ready.build()
    assert result["ready"] == [model] and result["needs_review"] == [sibling]
    assert "media" not in model and len(result["pc_captures"]) == 2
    assert "media" not in sibling and sibling["rights"] == "unknown"
    monkeypatch.setitem(release.registry.CATALOG, "Wrong game", "crafter-play")
    assert not build_ready.build()["ready"]


def test_recheck_pass_and_duplicate_sources(repo):
    handoff = repo / "docs/video-handoff/ready.json"
    model = json.loads(handoff.read_text())["ready"][0]
    save(handoff, {"ready": [model], "not_ready": [model]})
    assert not release.game_report(repo=repo)[0]["studio_ready"]
    for invalid in (
        {"verdict": "Fail"},
        {"hf_revision": None},
        {"game_id": "wrong"},
        {"weights_sha256": "short"},
    ):
        save(handoff, {"ready": [{**model, **invalid}]})
        assert not release.game_report(repo=repo)[0]["studio_ready"]
    assert release.passed("pass (narrow)")
    for status in (
        "pass round 1, round 2 failed",
        "blocked",
        "passing",
        "paused",
        None,
    ):
        assert not release.passed(status)


def test_changed_or_missing_bot_evidence_revokes_review(repo):
    doc = repo / "docs/screeps.md"
    doc.write_text("Test report v1")
    game = {"title": "Screeps", "game_id": "screeps", "licence": "free server"}
    game["rights"] = release.rights.rights_for(game)
    folder = repo / "devtools/next_games"
    save(folder / "registry.json", {"games": [game]})
    save(folder / "rights.json", {"Screeps": game["rights"]})
    task = {"id": "screeps", "doc": "docs/screeps.md", "status": "pass"}
    task_path = repo / "devtools/bot_arena/tasks.json"
    save(task_path, {"tasks": [task]})
    source = dict(task, kind="bot", verdict="pass", rights="distribution_eligible")
    save(repo / "docs/video-handoff/ready.json", {"ready": [source]})
    digest = release.game_report(repo=repo)[0]["source_sha256"]["screeps"]
    doc.write_text("Test report v2")
    assert release.game_report(repo=repo)[0]["source_sha256"]["screeps"] != digest
    doc.unlink()
    assert not release.game_report(repo=repo)[0]["studio_ready"]
    doc.write_text("Failed")
    save(task_path, {"tasks": [dict(task, status="fail")]})
    assert not release.game_report(repo=repo)[0]["studio_ready"]


def set_result(repo, headline, **fields):
    cat = repo / "docs/games/catalog.json"
    handoff = repo / "docs/video-handoff/ready.json"
    catalog = json.loads(cat.read_text())
    catalog["games"][0].update(verdict={"headline": headline, **fields})
    save(cat, catalog)
    ready = json.loads(handoff.read_text())
    ready["ready"][0]["verdict"] = headline
    save(handoff, ready)
    return release.game_report(repo=repo)[0]


@pytest.mark.parametrize(
    "headline", ["Not passed: 11 / 20", "Pending", "Untested", "Some words"]
)
def test_matching_nonpasses_never_become_source_evidence(repo, headline):
    row = set_result(repo, headline)
    assert not row["studio_ready"] and not row["source_sha256"]
    assert not row["editorial_only"]


def test_machine_status_and_private_draft_distinct_from_pass(repo):
    row = set_result(repo, "11 / 20")
    assert (
        row["editorial_only"] and not row["studio_ready"] and not row["source_sha256"]
    )
    assert set_result(repo, "11 / 20", status="PASSED")["studio_ready"]
    assert not set_result(repo, "Passed", status="NOT_TESTED")["studio_ready"]
    assert not set_result(repo, "Passed", passed=False)["studio_ready"]
    assert not set_result(repo, "Not passed: 11 / 20", status="PASSED")["studio_ready"]


def test_pc_captures_need_exact_source_and_game(repo, monkeypatch):
    monkeypatch.setattr(build_ready, "REPO", repo)
    cat = repo / "docs/games/catalog.json"
    model = json.loads(cat.read_text())["games"][0]
    sibling = dict(model, id="crafter-facing", repo="ruslanmv/autoteach-crafter-facing")
    save(cat, {"games": [model, sibling]})
    item = json.loads((repo / "docs/video-handoff/ready.json").read_text())["ready"][0]
    other = dict(
        item,
        id="autoteach-crafter-facing",
        hf_model="https://huggingface.co/" + sibling["repo"],
    )
    exact = {"game": "crafter", "source_id": item["id"]}
    captures = [{"game": "crafter"}, exact, dict(exact, game="flightgear")]
    monkeypatch.setattr(build_ready, "approved_models", lambda: [item, other])
    monkeypatch.setattr(build_ready, "pc_captures", lambda: captures)
    doc = build_ready.build()
    assert len(doc["ready"]) == 2 and doc["pc_captures"] == captures
    assert item["media"]["pc_captures"] == [exact] and "media" not in other


def test_assaultcube_commercial_permission_is_separate(repo):
    video = repo / "cut.mp4"
    video.write_bytes(b"fixture")
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    review = dict.fromkeys(release.CHECKS, True)
    review.update(
        source_id="fixture",
        source_sha256="hash",
        video_sha256=release.file_hash(video),
        reviewed_on=today,
        expires_on=today,
        owner_decision_ref="owner",
        rights_ref="evidence",
        commercial_rights=True,
        owner_monetization_approved=True,
    )
    for ref, expect in [
        (None, False),
        ("", False),
        ("evidence", False),
        ("owner", False),
        ("written grant", True),
    ]:
        row = dict(
            game_id="assaultcube",
            studio_ready=["fixture"],
            source_sha256={"fixture": "hash"},
        )
        release._check(
            row,
            dict(review, commercial_permission_ref=ref),
            video,
            {"commercial_promotion": "owner_ok"},
        )
        assert row["youtube_upload"] and row["youtube_monetize"] is expect
