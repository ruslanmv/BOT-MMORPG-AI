"""A clean native exit may still conceal a bot that cannot serve."""

import pytest

from devtools.blobby_volley.preflight import check_stream, probe


def row(tick, *, x=600, live=0, score=0):
    raw = [0] * 24
    raw[0], raw[9], raw[18], raw[14] = tick, x, live, score
    return " ".join(map(str, raw))


def test_opponent_must_serve_and_finish_a_point():
    assert check_stream([row(0), row(1, x=585, live=1), row(2, score=1)]) == {
        "active_ticks": 1,
        "moving_ticks": 1,
    }
    for lines in ([], [row(0), row(1)], [row(0), row(1, live=1, score=1)]):
        with pytest.raises(ValueError, match="moving ball"):
            check_stream(lines)
    with pytest.raises(ValueError, match="No complete"):
        check_stream([row(0), row(1, live=1, x=555)])
    with pytest.raises(ValueError, match="Invalid"):
        check_stream([row(0), row(2, live=1, x=555, score=1)])


def test_native_probe_is_idle_and_cannot_take_a_final_seed(monkeypatch):
    from types import SimpleNamespace
    from devtools.blobby_volley import preflight

    def fake(args, **kw):
        assert args == ["fixture", "bot", "1", "51", "5", "0", "24"]
        assert kw["input"] == b"0\n" * 13500
        assert kw["timeout"] == 30 and kw["check"]
        return SimpleNamespace(
            stdout="\n".join([row(0), row(1, x=585, live=1), row(2, score=1)]),
            stderr=b"",
        )

    monkeypatch.setattr(preflight.subprocess, "run", fake)
    assert probe("fixture", "bot", 1, 24)["moving_ticks"] == 1
