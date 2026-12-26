"""The open-world practice world (dev only): its parts exist and the world seeds of the M1 rule never mix."""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "devtools" / "open_world"


def test_the_practice_world_is_complete():
    for f in ("world.py", "check.py"):
        ast.parse((TOOL / f).read_text(encoding="utf-8"))
    lua = (TOOL / "aiquest" / "init.lua").read_text(encoding="utf-8")
    assert "function ops.goal" in lua and "function ops.where" in lua
    assert (TOOL / "aiquest" / "textures" / "aiquest_marker.png").is_file()


def test_training_check_practice_and_final_worlds_never_mix():
    text = (ROOT / "docs" / "open-world-m1-task.md").read_text(encoding="utf-8")
    ranges = [(int(a), int(b)) for a, b in re.findall(r"\| (\d{5})-(\d{5}) \|", text)]
    finals = [int(v) for v in re.findall(r"from (\d{5}) upwards", text)]
    assert len(ranges) == 6 and len(finals) == 2
    ends = sorted(ranges + [(f, f + 999) for f in finals])
    assert all(
        a[1] < b[0] for a, b in zip(ends, ends[1:])
    )  # no world is in two uses, in any version


def _walk():
    import importlib.util

    import pytest

    pytest.importorskip("cv2")
    before = list(sys.path)
    game = sys.modules.pop("game", None)
    try:
        spec = importlib.util.spec_from_file_location("ow_walk", TOOL / "walk.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.path[:] = before
        for n in ("world", "game"):
            sys.modules.pop(n, None)
        if game is not None:
            sys.modules["game"] = game


def test_the_marker_is_found_also_on_snow():
    import numpy as np
    from PIL import Image

    walk = _walk()
    mark = Image.open(TOOL / "aiquest" / "textures" / "aiquest_marker.png").convert("RGBA")  # fmt: skip
    for ground in ((250, 250, 252), (40, 90, 30), (214, 180, 90)):
        im = Image.new("RGB", (640, 360), ground)
        assert walk.find_marker(np.asarray(im)) is None
        im.paste(mark.resize((16, 16)), (392, 92), mark.resize((16, 16)))
        x, y = walk.find_marker(np.asarray(im))
        assert abs(x - 399.5) < 2 and abs(y - 99.5) < 2


def test_a_way_never_crosses_water_or_high_walls():
    import numpy as np

    walk = _walk()
    land = np.full((9, 9), 10)
    land[:, 4] = 13  # a wall three blocks high
    assert np.isinf(walk.way(land, (4, 0))[4, 8])
    land[:, 4] = -1004  # water
    assert np.isinf(walk.way(land, (4, 0))[4, 8])
    land[0, 4] = 11  # one step up, a bridge
    assert 8 < walk.way(land, (4, 0))[4, 8] < 20
