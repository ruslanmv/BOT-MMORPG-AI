"""The final's judge is the rule as written, and changed code cannot run it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_final as F  # noqa: E402


def rows(won, of, ms=100):
    return [{"end": "reached" if i < won else "time", "ms_between_decisions": ms} for i in range(of)]  # fmt: skip


def judged(m=15, no=10, old=0, blocked=8, ms=100, saved=True):
    nav = {"map": rows(m, 20, ms), "nomap": rows(no, 20), "route": rows(old, 20)}
    return F.judge_all(nav, rows(blocked, 10), saved)["verdict"]


def test_the_rule_exactly_at_its_limits():
    assert judged() == "PASS"
    assert judged(m=14, no=0) == "FAIL"
    assert judged(m=20, no=16) == "FAIL"  # only 4 better than without a map
    assert judged(m=20, no=0, old=16) == "FAIL"
    assert judged(blocked=7) == "FAIL"
    assert judged(ms=101) == "FAIL"
    assert judged(saved=False) == "FAIL"


def test_the_blocked_mazes_follow_from_the_layout_alone():
    m = F.blocked_mazes()
    assert len(m) == 10 and m[0] >= 37101 and m == sorted(m)
    assert all(F.Maze(s).reroute_edge() for s in m)


def test_changed_code_is_refused(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    pytest.importorskip("PIL")
    monkeypatch.setattr(F, "RESULTS", tmp_path)
    (tmp_path / "net").write_bytes(b"net")
    nets = [x for n in ("eyes", "legs", "route") for x in (f"--{n}", str(tmp_path / "net"))]  # fmt: skip
    assert F.main(["freeze", *nets]) == 0
    with pytest.raises(SystemExit, match="already frozen"):
        F.main(["freeze", *nets])
    (tmp_path / "net").write_bytes(b"another net")
    with pytest.raises(SystemExit, match="differ"):
        F.main(["run", *nets])
