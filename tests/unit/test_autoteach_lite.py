"""Offline AutoTeach Lite regression tests. No downloads or game input."""

import numpy as np
import pytest


def test_compact_batches_share_source_and_match_eager():
    torch = pytest.importorskip("torch")
    from bot_mmorpg.plugins.ai_training import dataset as ds

    frames = np.arange(5 * 6 * 8 * 3, dtype=np.uint8).reshape(5, 6, 8, 3)
    original = frames.copy()
    arrays = ds.ArraysForSplit(frames, np.arange(5) % 3, ["episode"])
    compact = ds.compact_dataset(arrays, 3)
    assert compact.tensors[0].dtype == torch.uint8
    assert np.shares_memory(frames, compact.tensors[0].numpy())
    expected = ds.make_torch_dataset(arrays, 3)
    for dataset in (expected, compact):
        assert len(dataset) == 5
    order = [4, 0, 3, 1, 2]
    loader = torch.utils.data.DataLoader(
        compact, batch_size=2, sampler=order, collate_fn=ds.normalized_batch
    )
    batches = list(loader)
    assert [len(x) for x, _ in batches] == [2, 2, 1]
    for i, tensor in enumerate(expected.tensors):
        assert torch.equal(torch.cat([pair[i] for pair in batches]), tensor[order])
    np.testing.assert_array_equal(frames, original)


@pytest.mark.parametrize("length", [1, 4])
def test_cached_logits_match_full_windows(length):
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from bot_mmorpg.scripts.models_pytorch import EfficientNetLSTM, EfficientNetWindow

    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(7)
        model = EfficientNetLSTM(temporal_frames=length, pretrained=False)
        stream = EfficientNetWindow(model)
        frames = torch.rand(length + 2, 3, 64, 96)
        with pytest.raises(RuntimeError):
            stream.step(frames[0])
        model.eval()
        with pytest.raises(ValueError):
            stream.step(frames)
        with torch.no_grad():
            for i, frame in enumerate(frames, 1):
                logits = stream.step(frame)
                if i < length:
                    assert logits is None
                else:
                    expected = model(frames[i - length : i].unsqueeze(0))
                    torch.testing.assert_close(logits, expected, atol=1e-6, rtol=1e-5)
        stream.reset()
        assert len(stream.features) == 0
        assert (stream.step(frames[0]) is None) == (length > 1)


def test_each_frame_is_encoded_once_in_chronological_order():
    torch = pytest.importorskip("torch")
    from bot_mmorpg.scripts.models_pytorch import EfficientNetWindow

    class Probe:
        training = False
        temporal_frames = 3
        calls = 0

        def backbone(self, x):
            self.calls += 1
            return x.flatten(1)

        def predict_from_features(self, window):
            return window[0, :, 0]

    model = Probe()
    stream = EfficientNetWindow(model)
    for i in range(7):
        result = stream.step(torch.full((3, 1, 1), i))
        if i >= 2:
            assert result.tolist() == [i - 2, i - 1, i]
    assert model.calls == 7


def test_exact_repeat_advances_time_and_survives_reused_capture_buffer():
    torch = pytest.importorskip("torch")
    from bot_mmorpg.scripts.models_pytorch import EfficientNetWindow

    class Probe(torch.nn.Module):
        temporal_frames = 3

        def __init__(self):
            super().__init__()
            self.backbone = torch.nn.Sequential(torch.nn.Dropout(), torch.nn.Flatten())

        def predict_from_features(self, window):
            return window[0, :, 0]

    model = Probe().eval()
    stream = EfficientNetWindow(model, reuse_identical=True)
    pixels = torch.zeros(3, 1, 1)
    # Mutate the same buffer, including a one-pixel change. A repeated frame
    # must shift the window even if the encoder can be skipped.
    values = [0, 0, 1, 1, 1, 2, 0]
    for i, value in enumerate(values):
        pixels[0] = value
        result = stream.step(pixels)
        if i < 2:
            assert result is None
        else:
            assert result.tolist() == values[i - 2 : i + 1]
    assert stream.reused == 3
    stream.reset()
    assert stream.step(pixels) is None and stream.reused == 0
    assert stream.step(pixels) is None and stream.reused == 1
    with pytest.raises(ValueError, match="changed"):
        stream.step(torch.ones(3, 2, 2))
    assert stream.step(pixels) is None and stream.reused == 0
    model.backbone.train()
    with pytest.raises(RuntimeError, match="eval"):
        stream.step(pixels)
    model.eval()
    assert stream.step(pixels) is None and stream.reused == 0


def test_replay_rejects_close_logits_that_change_actions():
    torch = pytest.importorskip("torch")
    from devtools.benchmark_autoteach_lite import check_parity

    with pytest.raises(AssertionError, match="actions"):
        check_parity(torch.tensor([-4e-7]), torch.tensor([4e-7]))
    with pytest.raises(AssertionError, match="Non-finite"):
        check_parity(torch.tensor([float("inf")]), torch.tensor([float("inf")]))


def test_int32_labels_work_like_on_windows():
    """numpy<2 on Windows makes default integers int32; one_hot needs int64 (first Windows PC run, 2026-12-23)."""
    torch = pytest.importorskip("torch")
    from bot_mmorpg.plugins.ai_training import dataset as ds

    frames = np.zeros((4, 2, 2, 3), dtype=np.uint8)
    arrays = ds.ArraysForSplit(frames, np.array([0, 1, 2, 1], dtype=np.int32), ["e"])
    for dataset in (ds.compact_dataset(arrays, 3), ds.make_torch_dataset(arrays, 3)):
        assert dataset.tensors[1].argmax(1).tolist() == [0, 1, 2, 1]
    assert torch.equal(
        ds.compact_dataset(arrays, 3).tensors[1],
        ds.make_torch_dataset(arrays, 3).tensors[1],
    )
