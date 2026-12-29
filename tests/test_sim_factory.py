"""Dev-only model factory: verdicts are honest and jobs report what happened."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "sim_games"))

import factory  # noqa: E402


def _fresh(f1, base, correct=90, pictures=100):
    return {
        "macro_f1": f1,
        "correct": correct,
        "pictures": pictures,
        "baseline_always_most_common": {"macro_f1": base},
    }


def test_verdict_needs_gate_margin_and_a_real_improvement():
    assert not factory.verdict(None, None)["ready_to_publish"]  # gate said no
    assert not factory.verdict(_fresh(0.30, 0.25), None)[
        "ready_to_publish"
    ]  # ~guessing
    ok = factory.verdict(_fresh(0.95, 0.25), None)
    assert ok["ready_to_publish"] and ok["card_score"] == "90/100 on new recordings"
    lo, hi = ok["card_score_range95"]
    assert 0.82 < lo < 0.84 and 0.94 < hi < 0.96  # 90/100: about 83 %-95 %
    same = factory.verdict(_fresh(0.95, 0.25), _fresh(0.95, 0.25))
    assert not same["ready_to_publish"] and "not better" in same["why"]
    assert factory.verdict(_fresh(0.97, 0.25), _fresh(0.95, 0.25))["ready_to_publish"]


def test_recorders_use_new_seeds_and_known_games():
    assert "--seed=7" in factory.recorder_args("crafter", 500, 7)
    assert "--tracks=2" in factory.recorder_args("carracing", 500, 1)
    with pytest.raises(ValueError):
        factory.recorder_args("gta_v", 10, 1)  # commercial games are never recorders


def test_failed_job_is_reported_not_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "JOBS", tmp_path)
    monkeypatch.setattr(factory, "installed", lambda sim: False)
    code = factory.main(["make", "crafter", "--job", "j1", "--pictures", "100"])
    st = json.loads((tmp_path / "j1" / "status.json").read_text())
    assert (
        code == 1
        and st["state"] == "failed"
        and "not installed" in st["result"]["error"]
    )


def test_optimize_reuses_the_current_models_recordings(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "SIMS", tmp_path)
    monkeypatch.setattr(factory, "RUNS", tmp_path / "runs")
    prem = tmp_path / "autoteach-crafter" / "premium"
    (prem / "jobs").mkdir(parents=True)
    (prem / "jobs" / "job_1.json").write_text(
        json.dumps({"plan": {"dataset_id": "d1"}})
    )
    (prem / "datasets" / "d1").mkdir(parents=True)
    (prem / "datasets" / "d1" / "manifest.json").write_text(
        json.dumps({"source": "devtools/sim_games crafter runs a-train, b-train"})
    )
    for n in ("a-train", "b-train"):
        (tmp_path / "runs" / n).mkdir(parents=True)
        (tmp_path / "runs" / n / "truth.jsonl").write_text("")
    got = factory.training_runs_of("crafter", {"job_id": "job_1"})
    assert [p.name for p in got] == ["a-train", "b-train"]
    assert factory.training_runs_of("crafter", {"job_id": "missing"}) == []
