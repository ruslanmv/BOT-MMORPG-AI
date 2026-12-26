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


def test_store_package_loads_through_the_shared_safe_loader(tmp_path):
    """A kart_pilot store package (student_manifest.json) loads via export.load_bundle with the hash check."""
    import json

    from bot_mmorpg.plugins.ai_training import export as ex

    m = kp.build_model(pretrained=False).eval()
    d = tmp_path / "pkg"
    d.mkdir()
    torch.save({"model_state_dict": m.state_dict()}, d / "model.pth")
    man = {"bundle_version": 1, "architecture": "kart_pilot", "weights_file": "model.pth",
           "weights_sha256": kp.sha256(d / "model.pth"), "model_id": "x", "game_id": "supertuxkart",
           "preprocessing": {"input_shape": [kp.VIEW_H, kp.VIEW_W, 3]},
           "label_schema": {"type": "single_label", "classes": [str(b) for b in kp.STEER_BINS]}}  # fmt: skip
    (d / "student_manifest.json").write_text(json.dumps(man))
    back, _ = ex.load_bundle(d)
    assert all(
        torch.equal(a, b)
        for a, b in zip(back.state_dict().values(), m.state_dict().values())
    )
    loaded, _ = kp.load(d)  # the player uses the same path
    assert type(loaded).__name__ == "KartPilot"
    man["weights_sha256"] = "0" * 64
    (d / "student_manifest.json").write_text(json.dumps(man))
    with pytest.raises(ex.ExportError):
        ex.load_bundle(d)


def test_supertuxkart_is_a_registered_player_with_its_game_page():
    from bot_mmorpg.plugins.gameplay import packages as pk
    from bot_mmorpg.plugins.gameplay.adapter import ALLOWED_OFFLINE_GAMES

    assert "supertuxkart" in pk.PLAYERS and "supertuxkart" in ALLOWED_OFFLINE_GAMES
    assert pk.GAMES["supertuxkart"]["site"].startswith("https://")
