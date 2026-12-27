"""What a gamepad reports, in words. Without a gamepad."""

import importlib.util
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "devtools/windows_pc/gamepad_read.py"
spec = importlib.util.spec_from_file_location("gamepad_read", FILE)
pad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pad)


def _raw(**k):
    rest = {"x": 32768, "y": 32768, "z": 32768, "r": 32768, "pov": 65535}
    return pad.Now(**{**rest, **k})


def test_nothing_is_held_at_rest():
    s = pad.state(_raw())
    assert s["held"] == [] and s["l2"] == s["r2"] == 0
    assert max(map(abs, (*s["left"], *s["right"]))) < 0.01


def test_buttons_sticks_and_the_cross_have_their_names():
    s = pad.state(_raw(buttons=0b10000010, x=65535, r=0, v=65535, pov=4500))
    assert s["held"] == ["cross", "r2", "up", "right"]
    assert s["left"][0] == 1 and s["right"][1] == -1 and s["r2"] == 1
    assert pad.state(_raw(pov=0))["held"] == ["up"]
