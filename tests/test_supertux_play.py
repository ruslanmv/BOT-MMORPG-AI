"""SuperTux play rule: the verdict is counted in whole numbers and refused without full evidence."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "supertux"))

import compare  # noqa: E402
import harness  # noqa: E402

LEVELS = [f"w/l{i}" for i in range(15)]


def rows(finished: int, levels=LEVELS, error_at=None):
    return [
        {
            "level": lv,
            "finished": i < finished,
            "error": "boom" if lv == error_at else None,
        }
        for i, lv in enumerate(levels)
    ]


def test_two_players_that_do_nothing_do_not_pass():
    assert compare.verdict(rows(0), rows(0), LEVELS)["verdict"] == "FAIL"


def test_missing_or_broken_runs_give_no_verdict():
    assert (
        compare.verdict(rows(15, LEVELS[:14]), rows(0), LEVELS)["verdict"]
        == "NO VERDICT"
    )
    assert (
        compare.verdict(rows(15, error_at="w/l3"), rows(0), LEVELS)["verdict"]
        == "NO VERDICT"
    )
    assert (
        compare.verdict(rows(15) + rows(15)[:1], rows(0), LEVELS)["verdict"]
        == "NO VERDICT"
    )  # a second run


def test_exact_limits():
    assert compare.verdict(rows(8), rows(4), LEVELS)["verdict"] == "PASS"
    assert (
        compare.verdict(rows(7), rows(0), LEVELS)["verdict"] == "FAIL"
    )  # 7 of 15 is not 8
    assert compare.verdict(rows(8), rows(5), LEVELS)["verdict"] == "FAIL"  # only 3 more


def test_goal_and_printer_in_every_sector(tmp_path):
    text = (
        '(supertux-level\n  (sector\n    (name "main")\n    (init-script "a();")\n  )\n'
        '  (sector\n    (name "two")\n    (sequencetrigger\n      (sequence "endsequence")\n      (width 32)\n      (x 640)\n      (y 0)\n    )\n  )\n)\n'
    )
    src = tmp_path / "l.stl"
    src.write_text(text)
    assert harness.goal(text) == ("two", 640.0)
    out = tmp_path / "o.stl"
    harness.instrument(src, out)
    s = out.read_text()
    assert "a();;\nlocal t=0" in s and "BOTPOS main" in s and "BOTPOS two" in s
