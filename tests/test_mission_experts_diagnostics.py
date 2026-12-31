"""Metrics and instrumentation on synthetic arrays. No simulator or checkpoints."""

import json
from fractions import Fraction

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")
from devtools import mission_experts_diagnostics as diag  # noqa: E402


def test_ties_missing_classes_and_exact_auc_boundary():
    labels = np.array([0] * 5 + [1] * 10)
    assert diag._auc(labels == 0, np.zeros(len(labels))) == Fraction(1, 2)
    perfect = np.eye(len(diag.ACTIONS))[labels]
    imperfect = perfect.copy()
    # One inversion in each class out of 5 * 10 pairs. Exactly 0.02 behind.
    imperfect[[4, 5], :2] = [[0.4, 0.6], [0.6, 0.4]]
    scores = {
        (arm, seed): p
        for seed in diag.SEEDS
        for arm, p in (("shared", imperfect), ("separate", perfect))
    }
    result = diag._mission_auc(labels, scores)
    assert result["passed"] and result["mean_delta"] == -0.02
    assert result["excluded"] == list(diag.ACTIONS[2:])
    assert result["support"][diag.ACTIONS[0]] == 5
    assert result["by_seed"]["17"] == {"shared": 0.98, "separate": 1.0}
    imperfect[6, :2] = [0.6, 0.4]
    assert not diag._mission_auc(labels, scores)["passed"]
    assert not diag._mission_auc(np.zeros(4), {})["passed"]
    imperfect[0, 0] = np.nan
    with pytest.raises(ValueError, match="probabilities"):
        diag._mission_auc(labels, scores)


def test_latency_uses_unrounded_medians():
    times = dict(
        shared_all=[700, 700, 4000],
        separate_all=[1000] * 3,
        routed=[150] * 3,
        archived=[100] * 3,
    )
    result = diag._summary(times)
    assert result["shared_ratio"] == 0.7 and result["passed"]
    assert result["routed_ratio"] == 1.5
    times["shared_all"][0] += 1
    assert not diag._summary(times)["passed"]


class ToyNet(torch.nn.Module):
    def __init__(self, value=1):
        super().__init__()
        self.backbone = torch.nn.Linear(1, 1, bias=False).requires_grad_(False)
        self.backbone.weight.fill_(value)
        self.inputs = []
        self.routes = []

    def features(self, frames):
        assert torch.is_inference_mode_enabled()
        assert torch.get_num_threads() == 1
        self.inputs.append(len(frames))
        return self.backbone(torch.from_numpy(frames[:, 0, 0, :1]).float())

    def logits(self, seq, kinds):
        assert len(seq) == len(kinds)
        self.routes.append((seq.shape[1], tuple(kinds.tolist())))
        return torch.nn.functional.one_hot(
            seq[..., 0].long(), len(diag.ACTIONS)
        ).float()


def _models():
    return {(arm, seed): ToyNet() for arm in diag.ARMS for seed in diag.SEEDS}


def test_paired_raw_episodes_and_fresh_reads(monkeypatch):
    visits = []

    def fake_episode(world, kind):
        visits.append((world, kind))
        y = np.arange(19) % 2
        return y[:, None, None, None].astype(np.uint8), y

    monkeypatch.setattr(diag, "lesson", fake_episode)
    models = _models()
    archive = ToyNet(value=2)
    threads = torch.get_num_threads()
    out = diag.diagnostics(models, archive, [-2, -1])
    assert torch.get_num_threads() == threads
    json.dumps(out, allow_nan=False)
    assert out["auc_pass"]
    assert visits == [(world, k) for k in diag.KINDS for world in [-2, -1]]
    assert models["single", 17].inputs == [19] * 6
    n = diag.PAIRS + diag.WARMUP
    assert diag.PAIRS >= 50 and diag.WARMUP > 0
    assert archive.inputs == [14] * 3 + [1] * (n * len(diag.SEEDS))
    for seed in diag.SEEDS:
        expert = models["experts", seed]
        assert expert.inputs == [1] * (2 * n)
        assert expert.routes.count((15, (0, 1, 2))) == n
        assert out["timing"]["by_seed"][str(seed)]["routed_ratio"] > 0
        for index, kind in enumerate(diag.KINDS):
            net = models[kind, seed]
            assert net.inputs == [1] * n
            assert net.routes == [(19, (index,))] * 2 + [(15, (index,))] * n
            assert out["auc"][kind]["mean_shared"] == 1
    assert out["timing_pass"] == (out["timing"]["shared_ratio"] <= 0.7)


def test_fail_closed_before_reading_any_teacher(monkeypatch):
    monkeypatch.setattr(diag, "lesson", lambda *_: pytest.fail("unexpected teacher"))
    models, archive = _models(), ToyNet()
    out = diag.diagnostics(models, archive, [])
    assert not out["auc_pass"] and not out["timing_pass"]
    with pytest.raises(ValueError, match="Duplicate"):
        diag.diagnostics(models, archive, [-1, -1])
    models["travel", 43] = ToyNet(value=2)
    with pytest.raises(ValueError, match="identical frozen"):
        diag.diagnostics(models, archive, [-1])
