"""Kart Pilot (G02c SuperTuxKart driver): minimap, frame buffer, model shape, safe save/load."""

import math

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from bot_mmorpg.plugins.gameplay import kart_pilot as kp  # noqa: E402


def _straight_track():
    # a straight road along +z, 10 m segments, 16 m wide
    nodes = [((0.0, 0.0, z), (0.0, 0.0, z + 10.0)) for z in range(-50, 200, 10)]
    return nodes, [[16.0]] * len(nodes)


def test_minimap_draws_the_road_ahead_heading_up():
    nodes, widths = _straight_track()
    m = kp.minimap(nodes, widths, loc=(0.0, 0.0, 0.0), front=(0.0, 0.0, 1.0))
    assert m.shape == (kp.MAP, kp.MAP, 3) and m.dtype == np.uint8
    kx, ky = kp.KART_AT
    assert (
        m[5, kx].sum() > m[5, 2].sum()
    )  # road straight ahead (top middle), grass at the side
    # turning the kart 90 degrees right: the road now runs left-right through the kart
    r = kp.minimap(nodes, widths, loc=(0.0, 0.0, 0.0), front=(1.0, 0.0, 0.0))
    assert r[ky, 3].sum() > r[5, kx].sum()


def test_minimap_is_not_mirrored():
    # pystk2 x/z plane: for a kart heading +z, -x is on its LEFT (stk_drive.pursuit_steer: a positive cross
    # product means "target to the left"). A road bending toward -x must show on the left half of the map.
    nodes = [((0.0, 0, 0.0), (0.0, 0, 10.0)), ((0.0, 0, 10.0), (-40.0, 0, 20.0))]
    m = kp.minimap(nodes, [[8.0], [8.0]], loc=(0.0, 0.0, 0.0), front=(0.0, 0.0, 1.0))
    top = m[: kp.KART_AT[1] - 8].astype(int).sum(axis=(0, 2))
    assert top[: kp.MAP // 2 - 4].sum() > top[kp.MAP // 2 + 4 :].sum()


def test_frame_buffer_repeats_the_first_frame():
    b = kp.FrameBuffer()
    assert b.push("a") == ["a"] * kp.FRAMES
    assert b.push("b")[-1] == "b" and len(b.frames) == kp.FRAMES


def test_speed_rule_is_shared_and_simple():
    assert kp.speed_rule(5.0) == (1.0, False)
    assert kp.speed_rule(16.0) == (0.0, False)
    assert kp.speed_rule(25.0) == (0.0, True)
    assert (
        kp.STEER_BINS[kp.steer_bin(-0.9)] == -1.0
        and kp.STEER_BINS[kp.steer_bin(0.02)] == 0.0
    )


def test_model_outputs_one_score_per_steer_bin_and_saves_safely(tmp_path):
    m = kp.build_model(pretrained=False).eval()
    frames = [np.zeros((126, 224, 3), np.uint8)] * kp.FRAMES
    views, maps = kp.to_tensors(frames, np.zeros((kp.MAP, kp.MAP, 3), np.uint8))
    with torch.no_grad():
        out = m(views, maps)
    assert out.shape == (1, len(kp.STEER_BINS))
    man = kp.save(m, tmp_path / "pilot")
    assert man["schema"] == "kart-pilot.v1" and len(man["weights_sha256"]) == 64
    back, _ = kp.load(tmp_path / "pilot")
    with torch.no_grad():
        assert torch.allclose(back(views, maps), out, atol=1e-5)
    (tmp_path / "pilot" / "model.pth").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        kp.load(tmp_path / "pilot")


def test_encoder_is_frozen():
    m = kp.build_model(pretrained=False)
    assert not any(p.requires_grad for p in m.encoder.parameters())
    assert any(p.requires_grad for p in m.head.parameters())
    assert math.isclose(len(kp.STEER_BINS), 7)
