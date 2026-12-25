"""The open-world practice world (dev only): its parts exist and the world seeds of the M1 rule never mix."""

import ast
import re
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
    assert len(ranges) == 3
    final = int(re.search(r"from (\d{5}) upwards", text).group(1))
    ends = sorted(ranges) + [(final, final)]
    assert all(a[1] < b[0] for a, b in zip(ends, ends[1:]))
