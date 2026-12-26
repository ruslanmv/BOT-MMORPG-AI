"""The practice window's stream and teacher, without the game."""

import importlib.util
import io
import json
import math
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"devtools/veloren/{name}.py")  # fmt: skip
    m = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[name] = m  # dataclasses look their module up
    spec.loader.exec_module(m)
    return m


def test_pictures_are_read_between_other_lines_and_a_cut_one_ends_the_stream():
    pytest.importorskip("numpy")
    env = _load("picture_env")
    meta = {"t": "frame", "tick": 3, "pos": [1, 2, 3], "fwd": [1, 0], "vel": [3, 4, 0], "teacher": [0, 1, 0, 1],
            "dead": False, "bytes": 43200}  # fmt: skip
    line = json.dumps(meta).encode() + b"\n"
    s = io.BytesIO(b"some log line\n" + line + b"\n" * 43200 + line + b"x" * 10)
    f = env.read_frame(s)
    assert f.picture.shape == (90, 160, 3) and f.speed == 5 and f.tick == 3
    assert f.heading == pytest.approx(math.pi / 2)
    assert env.read_frame(s) is None


def test_the_teacher_turns_the_short_way_and_walks_only_when_facing_the_step():
    env = _load("picture_env")

    def act(look, step, up=0.0):
        return env.Teacher().act(env.Frame(None, (0, 0, 0), look, (*step, up, 1.0), 0, False, 0))  # fmt: skip

    right = act(0.0, (1, 0))  # facing +y, the step is towards +x
    assert right.yaw == env.TURN_MAX and not right.w
    ahead = act(0.05, (0, 1))
    assert ahead.w and -0.05 < ahead.yaw < 0 and not ahead.jump
    assert (
        act(math.pi - 0.1, (-0.05, -1)).yaw > 0
    )  # across the +-180 degree line, not all the way round
    assert act(0.0, (0, 1), up=1.0).jump


def test_the_client_channel_stays_offline_and_off_the_real_mouse():
    rs = (ROOT / "devtools/veloren/pilot/pilot.rs").read_text(encoding="utf-8")
    assert re.search(r"is_loopback\(\)\) \{\s*eprintln.*?exit\(2\)", rs, re.S)
    patch = (ROOT / "devtools/veloren/pilot/patch_client.py").read_text(encoding="utf-8")  # fmt: skip
    assert "pub fn grab_cursor" in patch and "return;" in patch
