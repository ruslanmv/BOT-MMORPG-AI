"""Reference audit (100 runnable references mission): canonical game names, controller check, honest counts."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")


def test_canonical_game_names_group_watch_and_play_models():
    from devtools.intelligence_lab.reference_audit import canonical_game

    assert (
        canonical_game("SuperTuxKart (the AI drives)")
        == canonical_game("SuperTuxKart: is a kart close ahead?")
        == "supertuxkart"
    )
    assert canonical_game("FlightGear: banking left, level or right?") == "flightgear"
    assert canonical_game("ViZDoom + Freedoom") == "vizdoom"
    assert canonical_game("") == "unknown"


def _classifier_bundle(d: Path, game_id="custom"):
    from bot_mmorpg.plugins.ai_training import export as ex
    from bot_mmorpg.scripts.models_pytorch import get_model

    d.mkdir(parents=True)
    m = get_model("mobilenet_v3", num_actions=3, pretrained=False).eval()
    torch.save({"model_state_dict": m.state_dict()}, d / "model.pth")
    man = {"bundle_version": 1, "architecture": "mobilenet_v3", "weights_file": "model.pth",
           "weights_sha256": ex._sha256(d / "model.pth"), "model_id": "m-" + d.name, "game_id": game_id,
           "task_id": "scene_recognition", "plan_hash": "p", "split_id": "s", "dataset_id": "ds",
           "preprocessing": {"input_shape": [64, 96, 3]}, "label_schema": {"classes": ["a", "b", "c"]}}  # fmt: skip
    (d / "student_manifest.json").write_text(json.dumps(man))
    return man


def _pilot_bundle(d: Path):
    from bot_mmorpg.plugins.gameplay import kart_pilot as kp

    d.mkdir(parents=True)
    m = kp.build_model(pretrained=False).eval()
    torch.save({"model_state_dict": m.state_dict()}, d / "model.pth")
    man = {"bundle_version": 1, "architecture": "kart_pilot", "weights_file": "model.pth", "weights_sha256": kp.sha256(d / "model.pth"),
           "model_id": "pilot", "game_id": "supertuxkart", "preprocessing": {"input_shape": [kp.VIEW_H, kp.VIEW_W, 3]},
           "label_schema": {"classes": [str(b) for b in kp.STEER_BINS]}}  # fmt: skip
    (d / "student_manifest.json").write_text(json.dumps(man))
    (d / "play_manifest.json").write_text(
        json.dumps({"evidence": {"verdict": "PASS"}, "controller": {"kind": "learned"}})
    )
    return man


def test_audit_counts_each_game_once_and_reports_unknown_provenance(tmp_path):
    from devtools.intelligence_lab.reference_audit import audit

    a = _classifier_bundle(tmp_path / "autoteach-stk-watch")
    p = _pilot_bundle(tmp_path / "autoteach-stk-play")
    b = _classifier_bundle(tmp_path / "autoteach-other")
    approved = [{"repo": "o/autoteach-stk-watch", "weights_sha256": a["weights_sha256"], "audience": "public", "kind": "watch"},
                {"repo": "o/autoteach-stk-play", "weights_sha256": p["weights_sha256"], "audience": "public", "kind": "runnable"},
                {"repo": "o/autoteach-other", "weights_sha256": "0" * 64, "audience": "dev", "kind": "watch"}]  # fmt: skip
    catalog = {"games": [{"repo": "o/autoteach-stk-watch", "title": "SuperTuxKart: kart close?"},
                         {"repo": "o/autoteach-stk-play", "title": "SuperTuxKart (the AI drives)"},
                         {"repo": "o/autoteach-other", "title": "Other Game"}]}  # fmt: skip
    rep = audit(
        [
            tmp_path / "autoteach-stk-watch",
            tmp_path / "autoteach-stk-play",
            tmp_path / "autoteach-other",
        ],
        approved,
        catalog,
    )
    assert (
        rep["smoke_passed"] == 2 and rep["smoke_failed"] == 1
    )  # 'other' differs from its approved digest
    assert rep["distinct_games"] == 1 and rep["runnable"] == [
        "supertuxkart"
    ]  # watch + play = one game
    assert (
        rep["provenance_unknown"]["code_revision"] == 3
        and rep["manifest_game_id_custom"] == 2
    )
    assert b["game_id"] == "custom"


def test_training_provenance_record_has_no_guesses(tmp_path):
    sys.path.insert(0, str(ROOT / "devtools" / "sim_games"))
    import argparse

    import train_from_sim as tfs

    run = tmp_path / "run"
    run.mkdir()
    (run / "truth.jsonl").write_text('{"frame": "f.png", "scene": "a"}\n')
    args = argparse.Namespace(seed=7, effort="quick", compact_batches=True, dedup=0.0)
    rec = tfs.provenance_record(
        "vizdoom",
        [run],
        "ds",
        {"frames": 1, "per_class": {"a": 1}},
        {"model_id": "m", "state": "review_ready"},
        args,
        12.3,
    )
    assert (
        rec["schema"] == "training-provenance.v1"
        and rec["game"] == "vizdoom"
        and rec["compact_batches"] is True
    )
    assert (
        len(rec["recordings_fingerprint_sha256"]) == 64
        and rec["resources"]["cost_usd"] == 0
    )
    assert rec["environment"]["cpu_count"] and rec["resources"]["peak_rss_mib"] > 0
