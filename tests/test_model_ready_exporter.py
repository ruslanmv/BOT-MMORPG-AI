"""G06: bot-model-export.v1 exporter (was model-ready.v1) -- deterministic, verified, refuses what it can't prove."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "model_ready")
)
import exporter as mr  # noqa: E402

REV = "a" * 40
W = "b" * 64
MAN = json.dumps({"weights_sha256": W, "task_id": "scene_recognition", "architecture": "mobilenet_v3",
                  "model_id": "autoteach-custom-x", "label_schema": {"classes": ["a", "b"]},
                  "preprocessing": {"input_shape": [126, 224, 3]}}).encode()  # fmt: skip
CARD = (
    b'---\nlicense: gpl-3.0\ngame_name: "SuperTuxKart"\nscore: "72% on 6 new tracks"\n---\n# x\n'
    b"| **6 tracks it never saw (the honest test)** | **1283 / 1782 (72 %)** |\n"
)
VIDEO = b"\x00\x00\x00\x18ftypmp42fake"
GAME = {"id": "stk", "name": "SuperTuxKart 1.5", "license": "GPL-3.0", "official_site": "https://supertuxkart.net/",
        "install": "pystk2"}  # fmt: skip
REPO_ID = "ruslanmv/autoteach-supertuxkart-karts"
APPROVED = {REPO_ID: {"repo_id": REPO_ID, "revision": REV, "weights_sha256": W, "audience": "public",
                      "approved_at": "2026-12-12"}}  # fmt: skip


def fetch(url, limit):
    if url.endswith(f"/resolve/{REV}/student_manifest.json"):
        return MAN
    if url.endswith(f"/resolve/{REV}/README.md"):
        return CARD
    if url.endswith("autoteach-supertuxkart-karts.mp4"):
        return VIDEO
    raise mr.store.StoreError("not found")


def build(**kw):
    args = dict(fetch=fetch, approved=APPROVED, bot_commit="c" * 40, game=GAME)
    args.update(kw)
    return mr.build(REPO_ID, **args)


def test_export_is_deterministic_and_verified():
    a, b = build(), build()
    assert mr.dumps(a) == mr.dumps(b)  # same input -> byte-identical file
    assert a["schema"] == "bot-model-export.v1" and a["status"] == "draft"
    m = a["model"]
    assert m["hf_commit"] == REV and m["weights_sha256"] == W
    assert m["manifest_sha256"] == hashlib.sha256(MAN).hexdigest()
    assert a["evidence"]["sha256"] == hashlib.sha256(VIDEO).hexdigest()
    assert m["model_kind"] == "perception" and a["control_certification"] is None
    assert (
        a["approvals"]["gameplay_approved"] is False and a["signature"] is None
    )  # never invented
    assert mr.validate(a) == [] and mr.check_registry(a, APPROVED) == []


def test_refuses_unapproved_and_changed_weights():
    with pytest.raises(mr.ExportError, match="not on the approved list"):
        build(approved={})
    bad = {REPO_ID: {**APPROVED[REPO_ID], "weights_sha256": "d" * 64}}
    with pytest.raises(mr.ExportError, match="do not match"):
        build(approved=bad)
    doc = build()
    moved = {REPO_ID: {**APPROVED[REPO_ID], "revision": "e" * 40}}
    assert mr.check_registry(doc, moved) == ["approved revision changed since export"]
    assert mr.check_registry(doc, {}) == ["model is no longer approved"]


def test_rejects_missing_rights_fake_control_traversal_and_secrets():
    with pytest.raises(mr.ExportError, match="licences|official_url"):
        build(game={})
    doc = build()
    fake = copy.deepcopy(doc)
    fake["control_certification"] = {"laps": 6}
    assert any("perception model cannot" in e for e in mr.validate(fake))
    policy = copy.deepcopy(doc)
    policy["model"]["model_kind"] = "policy"
    assert any("needs a control certification" in e for e in mr.validate(policy))
    trav = copy.deepcopy(doc)
    trav["evidence"]["url"] = "https://x/../../etc/passwd"
    assert any("traversal" in e for e in mr.validate(trav))
    leak = copy.deepcopy(doc)
    leak["source"]["dataset_id"] = "hf_" + "A" * 30
    assert any("credential" in e for e in mr.validate(leak))
    ev = copy.deepcopy(doc)
    ev["evidence"]["sha256"] = "123"
    assert any("evidence.sha256" in e for e in mr.validate(ev))
    assert mr.validate({"schema": "other"}) == ["schema must be bot-model-export.v1"]


def test_g06_draft_adds_fresh_test_limitations_presentation_and_checks_the_card():
    prov = json.dumps({"schema": "presentation-capture.v1", "video_sha256": "c" * 64,
                       "events_sha256": "d" * 64, "frames": 1800, "fps": 30}).encode()  # fmt: skip

    def with_presentation(url, limit):
        if url.endswith("/presentation/autoteach-supertuxkart-karts.json"):
            return prov
        return fetch(url, limit)

    doc = mr.build(
        REPO_ID,
        fetch=with_presentation,
        approved=APPROVED,
        bot_commit="b" * 40,
        game=GAME,
    )
    assert doc["schema"] == "bot-model-export.v1"
    ft = doc["metrics"]["fresh_test"]
    assert (ft["numerator"], ft["denominator"]) == (1283, 1782) and len(
        ft["levels"]
    ) == 6
    assert doc["limitations"][0]["count"] == 399 and "only watches" in doc["driver"]
    assert (
        doc["presentation"]["video_sha256"] == "c" * 64
        and doc["control_certification"] is None
    )
    assert mr.validate(doc) == []
    # an older model-ready.v1 export still validates
    assert mr.validate(dict(doc, schema="model-ready.v1")) == []

    # the reviewed numbers must agree with the card
    def other_card(url, limit):
        if url.endswith("/README.md"):
            return CARD.replace(b"1283 / 1782", b"1200 / 1782")
        return fetch(url, limit)

    with pytest.raises(mr.ExportError, match="differ from the model card"):
        mr.build(
            REPO_ID, fetch=other_card, approved=APPROVED, bot_commit="b" * 40, game=GAME
        )


def test_files_the_exporter_reads_are_committed():
    """Regression: fresh_tests.json and the example manifests were ignored by the
    repo's '*.json' rule, so a fresh checkout (CI) had no fresh-test numbers."""
    import subprocess

    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "docs/model-ready"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    if not tracked:
        pytest.skip("not a git checkout")
    assert "docs/model-ready/fresh_tests.json" in tracked
    assert any(p.startswith("docs/model-ready/bot-model-export/") for p in tracked)
    assert len([p for p in tracked if p.startswith("docs/model-ready/examples/")]) >= 16
