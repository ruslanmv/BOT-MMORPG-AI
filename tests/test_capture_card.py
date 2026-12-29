"""Judging the picture of a capture card, without a card."""

import importlib.util
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "devtools/windows_pc/capture_card.py"
spec = importlib.util.spec_from_file_location("capture_card", FILE)
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)

TIMES = [i / 30 for i in range(301)]


def _judge(times=TIMES, light=None, moved=None):
    n = len(times)
    return card.judge(times, light or [40.0] * n, moved or [5.0] * n, 10)


def test_a_clear_moving_picture_passes():
    r = _judge()
    assert r["passed"] and r["a_second"] == 30.0


def test_black_frozen_slow_or_missing_pictures_do_not_pass():
    n = len(TIMES)
    assert not _judge(light=[0.0] * 30 + [40.0] * (n - 30))["passed"]
    frozen = _judge(moved=[5.0] * 100 + [0.0] * 90 + [5.0] * (n - 190))
    assert not frozen["passed"] and frozen["longest_frozen_s"] == 3.0
    assert not _judge(times=[i / 15 for i in range(151)])["passed"]
    assert not card.judge([], [], [], 10)["passed"]
