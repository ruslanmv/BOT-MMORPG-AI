"""What a gamepad reports, in words. Without a gamepad."""

import importlib.util
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "devtools/windows_pc/gamepad_read.py"
spec = importlib.util.spec_from_file_location("gamepad_read", FILE)
pad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pad)


def _report(sticks=(128, 128, 128, 128), l2=0, r2=0, first=8, second=0, third=0):
    return bytes([1, *sticks, l2, r2, 0, first, second, third]) + bytes(53)


def test_nothing_is_held_at_rest():
    s = pad.state(_report())
    assert s["held"] == [] and s["l2"] == s["r2"] == 0
    assert max(map(abs, (*s["left"], *s["right"]))) < 0.01


def test_buttons_sticks_and_the_cross_have_their_names():
    s = pad.state(_report((255, 128, 128, 0), r2=255, first=0x21, second=0x08, third=2))
    assert s["held"] == ["cross", "r2", "touchpad", "up", "right"]
    assert s["left"][0] == 1 and s["right"][1] == -1 and s["r2"] == 1
    assert pad.state(_report(first=6))["held"] == ["left"]


def test_other_reports_are_not_read_as_buttons():
    assert pad.state(bytes([49]) + bytes(63)) is None and pad.state(b"") is None
