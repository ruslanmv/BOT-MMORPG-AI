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


def test_balanced_clips_do_not_cross_episodes():
    data = [(range(n), None, k) for k, n in enumerate((55, 75, 96))]
    batches = list(exp.batches(data, 19))
    assert batches == list(exp.batches(data, 19))
    for batch in batches:
        assert len(set(map(len, batch))) == 1
        for k, clips in enumerate(batch):
            for i, t in clips:
                assert data[i][2] == k
                assert t + exp.CLIP <= len(data[i][0])
    with pytest.raises(ValueError):
        list(exp.batches(data[:2], 19))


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
