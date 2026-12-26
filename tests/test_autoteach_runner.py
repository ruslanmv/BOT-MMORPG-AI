"""Premium AutoTeach runner: end-to-end offline fixture, approval, cancel,
timeout, gates/rejection, rollback, export safety. CPU only, network denied."""

import json
import threading
import time

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import export as ex
from bot_mmorpg.plugins.ai_training import runner as rn
from bot_mmorpg.plugins.ai_training.advisor import propose_plan

VISUAL = {
    "game_id": "autoteach_courier",
    "platform_id": "research_sim",
    "connector_id": "research_simulator",
    "mode": "visual_only",
    "task_id": "scene_recognition",
    "teacher_route": "none",
    "effort": "quick",
}
SIM = dict(
    VISUAL,
    mode="simulator_teacher",
    task_id="courier_navigation",
    teacher_route="planner",
)


def tiny(sel, **over):
    p = propose_plan(sel, hardware={"cuda": False})
    p.epochs = 2
    p.max_storage_mb = 48  # -> 12 fixture episodes
    p.eval_episodes = 5
    for k, v in over.items():
        setattr(p, k, v)
    p.validate()
    return p


@pytest.fixture
def mgr(tmp_path):
    return rn.AutoTeachManager(tmp_path)


@pytest.fixture
def accept_gate(monkeypatch):
    """Pipeline-mechanics tests must not depend on a 2-epoch model learning.
    The real gate is exercised in test_gate_rejects_and_keeps_previous and in
    the recorded evidence runs."""
    calls = []

    def gate(candidate, baseline, min_improvement, previous=None):
        calls.append((candidate, baseline, previous))
        return {"accepted": True, "reasons": [], "note": "test override"}

    monkeypatch.setattr(rn.ev, "gate", gate)
    return calls


def test_visual_fixture_end_to_end_offline(mgr, tmp_path, accept_gate):
    (tmp_path / "active_model.json").write_text('{"model_id": "user-choice"}')
    p = tiny(VISUAL, min_improvement=0.0)
    with ex.deny_network():
        rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "review_ready", (rec.reason, rec.artifacts.get("error_trace"))
    states = [h["state"] for h in rec.history]
    assert states[:4] == ["queued", "preflight", "collecting", "training"] and states[
        -2:
    ] == ["exporting", "review_ready"]
    t = rec.metrics["test"]
    assert t["candidate"]["samples"] > 0 and "baseline_majority" in t
    assert rec.metrics["offline_validation"]["parity"]["ok"]
    assert rec.artifacts["activated"] is False
    # active model untouched; candidate registered as "testing" in ModelHub layout
    assert json.loads((tmp_path / "active_model.json").read_text()) == {
        "model_id": "user-choice"
    }
    dest = tmp_path / "trained_models" / "autoteach_courier" / rec.artifacts["model_id"]
    meta = json.loads((dest / "metadata.json").read_text())
    assert meta["status"] == "testing"
    man = json.loads((dest / "student_manifest.json").read_text())
    assert "api_key" not in json.dumps(man) and man["label_provenance"] == {
        "simulator_state": man["label_provenance"]["simulator_state"]
    }
    # weights load without pickle code execution
    ck = torch.load(dest / "model.pth", map_location="cpu", weights_only=True)
    assert ck["model_name"] == "mobilenet_v3" and ck["num_actions"] == 4
    # episodes never shared between splits
    assert sum(rec.artifacts["split_episode_counts"].values()) == 12
    # persisted job survives a manager restart
    again = rn.AutoTeachManager(tmp_path).get(rec.job_id)
    assert again.state == "review_ready"


def test_approval_hash_required(mgr):
    p = tiny(VISUAL)
    with pytest.raises(rn.ApprovalError):
        mgr.start(p.to_dict(), "0" * 64, run_async=False)
    d = p.to_dict()
    h = p.plan_hash
    d["epochs"] = 3  # edited after approval
    with pytest.raises(rn.ApprovalError):
        mgr.start(d, h, run_async=False)


def _slow_sim_plan():
    return tiny(
        SIM,
        teacher_episodes=400,
        epochs=30,
        max_improvement_rounds=0,
        max_wall_time_s=600,
    )


def test_idempotent_start_busy_and_cancel(mgr, tmp_path):
    p = _slow_sim_plan()
    rec = mgr.start(p.to_dict(), p.plan_hash)
    assert mgr.start(p.to_dict(), p.plan_hash).job_id == rec.job_id
    other = tiny(VISUAL)
    with pytest.raises(rn.BusyError):
        mgr.start(other.to_dict(), other.plan_hash)
    deadline = time.time() + 60
    while rec.state in ("queued", "preflight") and time.time() < deadline:
        time.sleep(0.05)
    mgr.cancel(rec.job_id)
    rec = mgr.wait(rec.job_id, timeout=120)
    assert rec.state == "cancelled"
    assert not (tmp_path / "trained_models").exists()
    assert not [t for t in threading.enumerate() if t.name == rec.job_id]


def test_wall_time_limit_fails_without_registering(mgr, tmp_path, monkeypatch):
    real = rn.JobContext

    def expired(deadline):
        return real(deadline=time.monotonic() - 1)

    monkeypatch.setattr(rn, "JobContext", expired)
    p = tiny(VISUAL)
    rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "failed" and "wall-time" in rec.reason
    assert not (tmp_path / "trained_models").exists()


def test_gate_rejects_and_keeps_previous(mgr, tmp_path):
    p = tiny(VISUAL, min_improvement=1.0)  # impossible margin
    rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "rejected" and "previous model kept" in rec.reason
    lin = mgr.lineage("autoteach_courier", "scene_recognition").load()
    assert lin["rejected"] and lin["current"] is None
    assert not (tmp_path / "trained_models").exists()


def test_previous_accepted_is_compared_and_rollback(mgr, accept_gate):
    p1 = tiny(VISUAL, min_improvement=0.0, seed=1)
    r1 = mgr.start(p1.to_dict(), p1.plan_hash, run_async=False)
    assert r1.state == "review_ready", r1.reason
    p2 = tiny(VISUAL, min_improvement=0.0, seed=2)
    r2 = mgr.start(p2.to_dict(), p2.plan_hash, run_async=False)
    assert r2.metrics["test"]["previous_accepted"] is not None  # same test episodes
    assert accept_gate[-1][2] is not None  # gate received the previous model's score
    lin = mgr.lineage("autoteach_courier", "scene_recognition")
    assert r2.state == "review_ready"
    assert lin.load()["current"] == r2.artifacts["model_id"]
    after = lin.rollback()
    assert after["current"] == r1.artifacts["model_id"]
    assert after["events"][-1]["event"] == "rollback"
    with pytest.raises(ValueError):
        while True:
            lin.rollback()


def test_human_demonstration_blocked_without_verified_telemetry(mgr):
    from bot_mmorpg.plugins.ai_training.schemas import (
        AutoTeachPlan,
        PlanValidationError,
    )

    d = tiny(VISUAL).to_dict()
    d.update(
        game_id="gta_v",
        platform_id="ps5",
        connector_id="ps5_elgato_hdmi",
        mode="human_demonstration",
        task_id="imitate_recorded_play",
        dataset_id="my-recording",
        teacher_route="none",
    )
    plan = AutoTeachPlan.from_dict(d).validate()
    rec = mgr.start(plan.to_dict(), plan.plan_hash, run_async=False)
    assert rec.state == "blocked" and "telemetry" in rec.reason
    with pytest.raises(PlanValidationError):
        propose_plan(
            {
                **VISUAL,
                **{
                    k: d[k]
                    for k in (
                        "game_id",
                        "platform_id",
                        "connector_id",
                        "mode",
                        "task_id",
                        "dataset_id",
                    )
                },
            }
        )


def test_gateway_teacher_blocked_without_gateway(mgr):
    p = tiny(VISUAL)
    d = p.to_dict()
    d.update(
        teacher_route="ollabridge_local", teacher_model="llava", max_teacher_requests=3
    )
    from bot_mmorpg.plugins.ai_training.schemas import AutoTeachPlan

    plan = AutoTeachPlan.from_dict(d).validate()
    rec = mgr.start(plan.to_dict(), plan.plan_hash, run_async=False)
    assert rec.state == "blocked" and "gateway" in rec.reason


def test_interrupted_job_is_marked_failed_on_restart(tmp_path):
    m = rn.AutoTeachManager(tmp_path)
    p = tiny(VISUAL)
    rec = rn.JobRecord(
        job_id="job_deadbeef0000",
        plan=p.to_dict(),
        plan_hash=p.plan_hash,
        state="training",
    )
    m._persist(rec)
    again = rn.AutoTeachManager(tmp_path).get("job_deadbeef0000")
    assert again.state == "failed" and "interrupted" in again.reason


def test_simulator_teacher_student_small_run(mgr):
    """Bounded smoke of the teacher->student->evaluate loop. Learning quality
    is measured in the evidence run, not asserted here."""
    p = tiny(SIM, teacher_episodes=20, max_improvement_rounds=1, eval_episodes=5)
    with ex.deny_network():
        rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state in ("review_ready", "rejected"), (
        rec.reason,
        rec.artifacts.get("error_trace"),
    )
    t = rec.metrics["test"]
    assert (
        t["candidate"]["seed_first"] >= 900_000
        and t["baseline_random"]["episodes"] == 5
    )
    assert [r["round"] for r in rec.metrics["rounds"]] == [0, 1]
    assert "improving" in [h["state"] for h in rec.history]


def test_bn_recalibration_fixes_eval_collapse():
    from torch.utils.data import DataLoader, TensorDataset

    from bot_mmorpg.scripts.models_pytorch import get_model

    torch.manual_seed(0)
    m = get_model("mobilenet_v3", num_actions=2, pretrained=False)
    x = torch.rand(16, 3, 32, 32) * 0.2 + 0.4
    stats_before = [
        b.running_mean.clone()
        for b in m.modules()
        if isinstance(b, torch.nn.BatchNorm2d)
    ]
    rn.recalibrate_batchnorm(
        m, DataLoader(TensorDataset(x, torch.zeros(16, 2)), batch_size=8)
    )
    bns = [b for b in m.modules() if isinstance(b, torch.nn.BatchNorm2d)]
    assert any(not torch.equal(a, b.running_mean) for a, b in zip(stats_before, bns))
    assert all(b.momentum == 0.01 for b in bns)  # restored
    assert not m.training


def test_deny_network_blocks_sockets():
    import socket

    with ex.deny_network(), pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)
    assert socket.socket.connect is not None


def test_bundle_hash_tamper_rejected(mgr, tmp_path, accept_gate):
    p = tiny(VISUAL, min_improvement=0.0)
    rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "review_ready"
    b = tmp_path / "premium" / "runs" / rec.job_id / "bundle" / "model.pth"
    b.write_bytes(b.read_bytes() + b"x")
    with pytest.raises(ex.ExportError):
        ex.load_bundle(b.parent)
    assert np.isfinite(rec.metrics["test"]["candidate"]["macro_f1"])


def test_cli_predict_labels_pictures_with_an_exported_model(mgr, tmp_path, accept_gate):
    from PIL import Image

    from bot_mmorpg.plugins.ai_training import cli

    p = tiny(VISUAL, min_improvement=0.0)
    rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "review_ready"
    bundle = tmp_path / "premium" / "runs" / rec.job_id / "bundle"
    pics = []
    for i, color in enumerate([(200, 30, 30), (30, 30, 200)]):
        path = tmp_path / f"shot{i}.png"
        Image.new("RGB", (300, 200), color).save(path)
        pics.append(str(path))
    out = cli.predict(bundle, pics)
    classes = ex.load_bundle(bundle)[1]["label_schema"]["classes"]
    assert [o["image"] for o in out] == pics
    assert all(o["label"] in classes for o in out)


def test_compact_reference_smoke(tmp_path, accept_gate):
    from devtools.intelligence_lab.reference_check import audit

    eager = rn.AutoTeachManager(tmp_path / "default")
    assert not eager.compact_batches
    manager = rn.AutoTeachManager(tmp_path, compact_batches=True)
    plan = tiny(VISUAL, min_improvement=0.0)
    with ex.deny_network():
        baseline = eager.start(plan.to_dict(), plan.plan_hash, run_async=False)
        rec = manager.start(plan.to_dict(), plan.plan_hash, run_async=False)
    assert baseline.state == "review_ready", baseline.reason
    assert rec.state == "review_ready", rec.reason
    assert rec.artifacts["compact_batches"]
    assert rec.metrics["test"] == baseline.metrics["test"]
    assert rec.metrics["trials"][0]["epochs"] == baseline.metrics["trials"][0]["epochs"]
    # Compare the selected weights and recalibrated BatchNorm buffers too.
    expected, _ = ex.load_bundle(baseline.artifacts["bundle_dir"])
    trained, _ = ex.load_bundle(rec.artifacts["bundle_dir"])
    torch.testing.assert_close(trained.state_dict(), expected.state_dict())
    bundle = tmp_path / "trained_models" / plan.game_id / rec.artifacts["model_id"]
    result = audit([bundle, bundle, tmp_path / "missing"])
    assert result["distinct_game_ids_smoke_passed"] == 1
    assert len(result["passed"]) == 2
    assert len(result["failures"]) == 1
    assert result["passed"][0]["plan_hash"] == plan.plan_hash
    (bundle / "model.pth").write_bytes(b"damaged")
    assert audit([bundle])["distinct_game_ids_smoke_passed"] == 0


def test_one_pass_scoring_matches_eager_across_masked_shards(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.ai_training import dataset as ds

    manager = rn.AutoTeachManager(tmp_path)
    root = manager.root / "datasets"
    writer = ds.DatasetWriter(
        root,
        "scores",
        purpose="test",
        game_id="game",
        platform_id="research_sim",
        label_classes=["light", "dark"],
        source="fixture",
    )
    for i, count in enumerate([20, 72, 10]):
        frames = np.arange(count * 3 * 4 * 3, dtype=np.uint8).reshape(count, 3, 4, 3)
        writer.add_episode(
            f"part{i}",
            frames,
            np.arange(count) % 2,
            provenance="synthetic_fixture",
            label_mask=(np.arange(count) % 5 != 0) & (i != 2),
        )
    ids = ["part2", "part0", "part1"]
    monkeypatch.setattr(manager, "_split", lambda *_: {"test": ids})

    class Classifier(torch.nn.Module):
        def __init__(self, sign):
            super().__init__()
            self.sign = sign
            self.batches = []

        def forward(self, x):
            self.batches.append(len(x))
            score = self.sign * (x[:, 0, 0, 0] - 0.5)
            return torch.stack([score, -score], dim=1)

    ctx = rn.JobContext(time.monotonic() + 60)
    original = ds.collect_split(root, "scores", ids)
    models = [Classifier(1), Classifier(-1)]
    expected = [
        rn.ev.macro_f1(original.labels, rn.ev.predict_classes(m, original.frames), 2)
        for m in models
    ]
    loads = []
    load = ds.load_episode

    def counted(root, dataset_id, entry):
        loads.append(entry["episode_id"])
        return load(root, dataset_id, entry)

    monkeypatch.setattr(ds, "load_episode", counted)
    for compact in (False, True):
        loads.clear()
        manager.compact_batches = compact
        candidate, previous = Classifier(1), Classifier(-1)
        result = manager._score_split(
            None, "scores", candidate, 2, "test", ctx, previous
        )
        assert loads == ids
        assert candidate.batches == previous.batches == [64, 9]
        assert result.candidate == dict(expected[0], episodes=3)
        assert result.previous == dict(expected[1], episodes=3)
        np.testing.assert_array_equal(result.labels, original.labels)
        np.testing.assert_array_equal(result.parity_sample, original.frames[:16])

    ctx.cancel_event.set()
    with pytest.raises(rn.Cancelled):
        manager._score_split(None, "scores", candidate, 2, "test", ctx)
    assert candidate.batches == [64, 9]
    (writer.dir / "episodes" / "part1.npz").write_bytes(b"damaged")
    with pytest.raises(ds.DatasetError, match="hash mismatch"):
        list(ds.iter_split_batches(root, "scores", ids, 64))


def test_damaged_incumbent_blocks_comparison_before_gate(tmp_path, accept_gate):
    manager = rn.AutoTeachManager(tmp_path, compact_batches=True)
    plan = tiny(VISUAL, epochs=1)
    lineage = manager.lineage(plan.game_id, plan.task_id)
    lineage.accept({"model_id": "keep", "bundle_dir": str(tmp_path / "missing")})
    with ex.deny_network():
        rec = manager.start(plan.to_dict(), plan.plan_hash, run_async=False)
    assert rec.state == "blocked" and "previous accepted" in rec.reason
    assert not accept_gate
    assert lineage.current()["model_id"] == "keep"
    assert not (tmp_path / "trained_models").exists()
