"""Portable player, no game executable required."""

import json

import pytest

from bot_mmorpg.plugins.gameplay.trigger_rally import FORMAT, load_model, predict


def _model():
    return dict(
        format=FORMAT,
        w1=[[int(i == j) for j in range(24)] for i in range(3)],
        w2=[[int(i == j) for j in range(3)] for i in range(24)],
        b1=[0.0] * 24,
        b2=[-0.25, 0.1, -0.5],
    )


def test_driver_actions(tmp_path):
    p = tmp_path / "model.json"
    p.write_text(json.dumps(_model()))
    model = load_model(p)
    assert predict(model, (0.75, -1.0, 0.75)) == pytest.approx((0.5, 0.1, 0.25))
    assert predict(model, (9, 8, 7)) == (1, 1, 1)
    model["b2"][0] = -3.0
    assert predict(model, (0, 0, 0)) == (-1, 0.1, 0)
    for invalid in [(0, 0), (0, float("nan"), 1), (0, 3, float("inf"))]:
        with pytest.raises(ValueError):
            predict(model, invalid)


@pytest.mark.parametrize(
    "field,invalid",
    [
        ("format", "wrong"),
        ("b1", [float("nan")] * 24),
        ("w1", [[0.0] * 23] * 3),
        ("w2", []),
        ("b2", [False, 1, 1]),
    ],
)
def test_bad_rally_weights(tmp_path, field, invalid):
    p = tmp_path / "bad.json"
    model = _model()
    model[field] = invalid
    p.write_text(json.dumps(model))
    with pytest.raises(ValueError):
        load_model(p)
    p.write_bytes(b" " * 65537)
    with pytest.raises(ValueError, match="Oversized"):
        load_model(p)
