"""Model Store playback uses the revision that passed the gate, even after a new upload."""

from __future__ import annotations

import hashlib
import json

import pytest

from bot_mmorpg.plugins.ai_training import signing, store
from bot_mmorpg.plugins.gameplay import packages

REPO = "tester/autoteach-pickaxe"
PIN = "1" * 40
HEAD = "2" * 40


@pytest.fixture
def hub(monkeypatch):
    """The newer draft has identical weights but claims a different game and score."""
    monkeypatch.setattr(signing, "TRUSTED_KEYS", {})
    raw = json.dumps(
        {
            "schema": "crafter-tiles.v1",
            "classes": ["blocked", "open", "tree"],
            "coef": [[0] * 3 for _ in range(21)],
        }
    ).encode()
    digest = hashlib.sha256(raw).hexdigest()
    entry = {
        "repo_id": REPO,
        "kind": "runnable",
        "revision": PIN,
        "weights_sha256": digest,
        "model_id": "test-player",
    }
    urls = []
    info = {"sha": PIN, "id": REPO}
    scores = {
        "candidate": {"episodes": 40, "success_rate": 1.0},
        "baseline_random": {"success_rate": 0.0},
        "baseline_blind": {"success_rate": 0.55},
    }
    files = ("model.pth", "student_manifest.json", "play_manifest.json")

    def fetch(url, limit):
        urls.append(url)
        api = f"{store.HF_BASE}/api/models/{REPO}"
        if url == store.APPROVED_URL:
            return json.dumps({"models": [entry]}).encode()
        if url in (api, f"{api}/revision/{PIN}"):
            return json.dumps(
                {
                    **(info if url != api else {"sha": HEAD, "id": REPO}),
                    "tags": [store.TAG],
                    "siblings": [{"rfilename": f} for f in files],
                }
            ).encode()
        rev, filename = url.split("/resolve/")[1].split("/")
        assert filename in files
        if filename == "model.pth":
            return raw
        if filename == "play_manifest.json":
            return json.dumps(
                {
                    "schema": "play-package.v1",
                    "kind": "runnable",
                    "game_id": "crafter" if rev == PIN else "miniworld",
                    "controller": {"kind": "hybrid"},
                    "evidence": {"verdict": "PASS"},
                }
            ).encode()
        return json.dumps(
            {
                "model_id": entry["model_id"],
                "game_id": "crafter",
                "bundle_version": 1,
                "architecture": "crafter_policy",
                "weights_file": "model.pth",
                "weights_format": "json",
                "weights_sha256": digest,
                "preprocessing": {"input_shape": [64, 64, 3]},
                "label_schema": {"classes": ["blocked", "open", "tree"]},
                "metrics": scores
                if rev == PIN
                else {"candidate": {"success_rate": 0.1}},
            }
        ).encode()

    return fetch, urls, entry, info, scores


def test_details_and_download_use_approved_revision(hub, tmp_path):
    fetch, urls, _, _, _ = hub
    details = store.details(REPO, fetch=fetch)
    assert details["revision"] == PIN and details["test"]["candidate"] == 1
    assert details["test"]["baseline"] == 0.55
    assert details["test"]["baseline_label"] == "Blind gatherer"
    result = store.download(REPO, tmp_path, fetch=fetch)
    assert result["approved"] and result["revision"] == PIN
    assert store.installed(tmp_path)[0]["revision"] == PIN
    assert packages.scan(tmp_path)[0]["game_id"] == "crafter"
    assert urls.count(store.APPROVED_URL) == 2  # one snapshot per operation
    assert all(HEAD not in url for url in urls)


@pytest.mark.parametrize("pin", ["main", "../draft", "", None, 12, PIN + "\n"])
def test_bad_admin_pin_never_falls_back_to_main(hub, tmp_path, pin):
    fetch, urls, entry, _, _ = hub
    entry["revision"] = pin
    with pytest.raises(store.StoreError, match="revision"):
        store.download(REPO, tmp_path, fetch=fetch, accept_community=True)
    assert urls == [store.APPROVED_URL]


@pytest.mark.parametrize("changed", [{"id": "other/autoteach-x"}, {"sha": HEAD}])
def test_unexpected_revision_response_is_rejected(hub, tmp_path, changed):
    fetch, urls, _, info, _ = hub
    info.update(changed)
    with pytest.raises(store.StoreError, match="revision"):
        store.download(REPO, tmp_path, fetch=fetch)
    assert not any("/resolve/" in u and u != store.APPROVED_URL for u in urls)
    assert not store.installed(tmp_path)


def test_watch_keeps_the_current_card_and_stays_watch_only(hub, tmp_path):
    fetch, _, entry, _, _ = hub
    entry["kind"] = "watch"
    assert store.details(REPO, fetch=fetch)["revision"] == HEAD
    assert store.download(REPO, tmp_path, fetch=fetch)["revision"] == HEAD
    assert packages.scan(tmp_path)[0]["playable"] is False


def test_lower_success_rate_does_not_replace_stronger_baseline(hub):
    fetch, _, _, _, scores = hub
    scores["baseline_random"]["success_rate"] = 0.6
    result = store.details(REPO, fetch=fetch)
    assert result["test"]["baseline"] == 0.6
    assert result["test"]["baseline_label"] == "Guessing"


def test_search_has_room_for_players_alongside_watch_and_dev_models():
    from urllib.parse import parse_qs, urlparse

    def fetch(url, limit):
        if url == store.APPROVED_URL:
            return b'{"models":[]}'
        params = parse_qs(urlparse(url).query)
        size = int(params["limit"][0])
        assert params["filter"] == [store.TAG] and limit == store.MAX_API_BYTES
        assert size <= 1000
        return json.dumps(
            [
                {
                    "id": f"tester/autoteach-{i}",
                    "tags": [store.TAG],
                    "siblings": [{"rfilename": f} for f in store.REQUIRED],
                }
                for i in range(min(size, 151))
            ]
        ).encode()

    assert len(store.search(fetch=fetch)) == 151


def test_mixed_metrics_only_compare_like_scores(hub):
    fetch, _, _, _, scores = hub
    scores["baseline_majority"] = {"macro_f1": 0.99}
    scores["baseline_random"] = {"success_rate": 40}
    scores["baseline_other"] = {"distance_error": 0.9}
    assert store.details(REPO, fetch=fetch)["test"]["baseline"] == 0.55
    scores["candidate"] = {"macro_f1": 0.9, "samples": 20}
    test = store.details(REPO, fetch=fetch)["test"]
    assert test["metric"] == "macro_f1"
    assert test["baseline"] == 0.99 and test["baseline_label"] == "Guessing"


def test_legacy_approval_without_revision_still_uses_hash(hub, tmp_path):
    fetch, _, entry, _, _ = hub
    del entry["revision"]
    result = store.download(REPO, tmp_path, fetch=fetch)
    assert result["revision"] == HEAD and result["approved"]
    entry["weights_sha256"] = "0" * 64
    with pytest.raises(store.CommunityNotAccepted):
        store.download(REPO, tmp_path, fetch=fetch)
