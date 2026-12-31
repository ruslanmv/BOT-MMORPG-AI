"""Neural controls use synthetic frames only. Never open the held-out worlds."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")
from devtools import mission_experts as exp  # noqa: E402


def test_splits_include_attempts(monkeypatch):
    exp.check_splits()
    monkeypatch.setattr(exp, "CHECK", range(3600001, 3600002))
    with pytest.raises(ValueError, match="collision"):
        exp.check_splits()


@pytest.mark.parametrize("old", [900, 1900, 2900, 3900, 3959001])
def test_spent_splits_are_excluded(monkeypatch, old):
    monkeypatch.setattr(exp, "CHECK", [old])
    with pytest.raises(ValueError, match="collision"):
        exp.check_splits()


def test_balanced_clips_do_not_cross_episodes():
    data = [
        (torch.full((n, 2), i + 1), torch.arange(n) + i * 100, i % 3, keep)
        for i, (n, keep) in enumerate(
            [(55, 17), (75, 32), (96, 35), (1, 1), (3, 2), (40, 40)]
        )
    ]
    batches = list(exp.batches(data, 19))
    assert batches == list(exp.batches(data, 19))
    assert len(batches) > 1
    for arm in exp.ARMS:
        seen = []
        for batch in batches:
            x, y, kinds = exp.training_batch(data, batch, arm)
            assert x.shape[:2] == y.shape == (len(kinds), exp.CLIP)
            assert set(kinds.tolist()) == (
                {exp.KINDS.index(arm)} if arm in exp.KINDS else {0, 1, 2}
            )
            for features, labels, kind in zip(x, y, kinds):
                valid = labels != exp.IGNORE
                assert valid.any() and (features[~valid] == 0).all()
                i = int(labels[0]) // 100
                assert data[i][2] == kind and (features[valid] == i + 1).all()
                seen += labels[valid].tolist()
        assert sorted(seen) == [
            v
            for _, y, k, keep in data
            if arm not in exp.KINDS or exp.KINDS[k] == arm
            for v in y[: None if arm == "unmasked" else keep].tolist()
        ]
    with pytest.raises(ValueError):
        list(exp.batches(data[:2], 19))
    with pytest.raises(ValueError, match="prefix"):
        list(exp.batches([(*data[0][:3], 0), *data[1:]], 19))


def test_padding_has_zero_gradient_and_each_kind_has_equal_weight():
    y = torch.tensor([[0, exp.IGNORE], [1, 1], [1, 1]])
    p = torch.tensor(
        [[[1.0, 0.0], [8.0, 1.0]], [[0.0, 0.0], [0.0, 0.0]], [[0.0, 0.0], [0.0, 0.0]]],
        requires_grad=True,
    )
    loss = exp.balanced_loss(p, y, torch.tensor([0, 1, 1]))
    expected = -p.log_softmax(-1)[[0, 1], 0, [0, 1]].mean()
    torch.testing.assert_close(loss, expected)
    loss.backward()
    assert p.grad[0, 1].count_nonzero() == 0
    assert p.grad[0, 0].abs().sum() > 0


@pytest.mark.parametrize(
    "progress,keep",
    [([11, 12, 13], 1), ([9, 11, 12], 2), ([8, 9, 10], 3), ([0, 1, 1], 3)],
)
def test_student_crossing_goal_keeps_teacher_answer_and_all_prior_waits(
    monkeypatch, progress, keep
):
    from devtools import mission_bench as bench

    class World:
        def reset(self, seed):
            self.i = 0
            return np.array([0])

        def state(self):
            return {"defeated": progress[self.i - 1]}

        def step(self, action):
            assert action == 6  # student skill, never the teacher's wait
            self.i += 1
            return np.array([self.i]), 0, self.i == len(progress), {"events": []}

    class Player:
        def __init__(self, action):
            self.action = action

        def reset(self, kind):
            pass

        def act(self, frame, world):
            return self.action

    monkeypatch.setattr(bench, "MissionWorld", World)
    monkeypatch.setattr(exp.policies, "Teacher", lambda: Player(4))
    # Seed 5 starts with three student takeovers.
    frames, labels = exp.lesson(5, "fight", Player(6))
    assert frames[:, 0].tolist() == list(range(keep))
    assert labels.tolist() == [4] * keep
    _, full, n = exp.lesson(5, "fight", Player(6), with_cut=True)
    assert n == keep and len(full) == 3


def test_gate_and_teacher_free_stream(tmp_path):
    base = exp.MissionHeads()
    path = tmp_path / "weights.pt"
    torch.save(base.state_dict(), path)
    with pytest.raises(ValueError, match="digest"):
        exp.load_model(path, expected="wrong")
    shared = exp.load_model(path, True, exp.digest(path), fork=True)
    assert not any(p.requires_grad for p in shared.backbone.parameters())
    x = torch.randn(3, 17, 5184)
    kinds = torch.arange(3)
    with torch.no_grad():
        torch.testing.assert_close(shared.logits(x, kinds), base.logits(x, kinds))
        for i, head in enumerate(shared.head):
            head.bias[i] += 100
        assert torch.equal(
            shared.logits(x, kinds).argmax(-1), kinds[:, None].expand(-1, 17)
        )
        assert torch.equal(
            shared.logits(x[:, :8], kinds), shared.logits(x, kinds)[:, :8]
        ) or torch.allclose(
            shared.logits(x[:, :8], kinds), shared.logits(x, kinds)[:, :8], atol=1e-5
        )
        frames = np.random.default_rng(42).integers(
            256, size=(17, 80, 72, 3), dtype=np.uint8
        )
        scores = shared.logits(shared.features(frames)[None], torch.tensor([2]))[0]
        stream = torch.stack([shared.stream(f, "travel") for f in frames])
        torch.testing.assert_close(scores, stream, atol=1e-5, rtol=1e-5)
        assert len(shared._cache) == 15
        shared.reset_stream()
        assert not shared._cache
    # Backpropagation from a farm label may never supervise fight or travel.
    shared.logits(x[:1], kinds[:1]).sum().backward()
    assert shared.head[0].bias.grad.abs().sum() > 0
    assert all(head.bias.grad.count_nonzero() == 0 for head in shared.head[1:])
    assert shared.proj[0].weight.grad is not None
    assert shared.time.convs[0].weight.grad is not None
