"""Sorting finished walks into kinds for a training set (devtools/nav_data/stock.py). Made-up notes, no game."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "nav_data"))
import stock  # noqa: E402


def row(t, x, y=0.0, **k):
    return {"t": t, "at": [x, y], "way": 90, "keys": ["w"], "detect": "walking", "road": False} | k  # fmt: skip


def test_each_second_counts_once_for_the_first_kind_that_fits():
    rows = [row(t, 3.0 * t) for t in range(20)] + [row(40 + t, 90 + 3.0 * t) for t in range(10)]  # fmt: skip
    got = dict(stock.seconds(rows, [{"t": 19.5, "scores": [0.1, 0.2, 0.8]}]))
    assert got[0] == "left_out" and got[5] == "walking" and got[16] == "walking"
    assert [got[t] for t in (17, 18)] == ["obstacle"] * 2
    assert all(got[t] == "recovery" for t in range(19, 26)) and 30 not in got
    assert (
        got[40] == "left_out" and got[41] == "walking"
    )  # nothing is known about a gap


def test_after_the_last_try_it_is_still_recovery_for_eight_seconds():
    rows = [row(t, 3.0 * t) for t in range(30)]
    got = dict(stock.seconds(rows, [{"t": 5, "scores": [0.1, 0.8]}]))
    assert got[8] == got[15] == "recovery" and got[16] == "walking"


@pytest.mark.parametrize("way, gone, want", [(0, 4, "other_way"), (90, 4, "walking"), (0, 0.3, "left_out")])  # fmt: skip
def test_another_way_counts_only_when_she_turned_and_got_away(way, gone, want):
    wall = row(1, 0, detect="walking against a wall")
    rows = [row(0, 0), wall] + [row(1 + t, 0, -gone * t, way=way) for t in range(1, 5)]
    got = dict(stock.seconds(rows, []))
    assert got[1] == "obstacle" and got[2] == want


def test_a_way_round_that_ends_on_the_next_rock_does_not_count():
    rows = [row(0, 0), row(1, 0, detect="stuck, but the view moves")] + [row(1 + t, 0, -2.0 * t, way=0) for t in range(1, 9)]  # fmt: skip
    got = dict(stock.seconds(rows, [{"t": 4.5, "scores": [0.1, 0.9]}]))
    assert "other_way" not in got.values()


def test_paths_and_drawn_routes_are_route():
    rows = [row(t, 3.0 * t, road=t > 4) for t in range(9)]
    got = dict(stock.seconds(rows, []))
    assert got[4] == "walking" and got[6] == "route"
    assert dict(stock.seconds(rows, [], True))[3] == "route"


def _run(top, name, rows):
    d = top / name
    d.mkdir(parents=True)
    half = '\n{"t": 3, "a'  # the last line was not finished
    (d / "steps.jsonl").write_text("\n".join(map(json.dumps, rows)) + half)


def test_the_table_the_test_part_and_the_private_list(tmp_path, capsys):
    top, films = tmp_path / ".dev-data" / "runs", tmp_path / "films"
    films.mkdir()
    rows = [row(t, 3.0 * t, health=0.9 - 0.1 * (t > 3)) for t in range(11)]
    for n in range(10):
        _run(top, f"explore-{n}", rows)
        if n < 6:
            (films / f"explore-{n}.mp4").touch()
    _run(top / "copy", "explore-1", rows)  # a copy counts once
    say, _ = stock.stock([top], None, ["explore-0"])
    assert say["runs"] == 10 and say["kinds"]["walking"]["seconds"] == 90
    assert say["kinds"]["route"]["seconds"] == 10 and say["kinds"]["route"]["pictures"] == 100  # fmt: skip
    assert say["kinds"]["cliff"]["health_lost_to_look_at"] == 10 and "cliff" in say["missing"]  # fmt: skip
    out = tmp_path / ".dev-data" / "walks.jsonl"
    assert stock.main([str(top), "--videos", str(films), "--list", str(out)]) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["runs"] == 6 and "explore-" not in printed
    got = [json.loads(x) for x in out.read_text().splitlines()]
    assert len(got) == 60 and all(x["part"] == stock.part(x["run"]) for x in got)
    with pytest.raises(SystemExit):
        stock.main([str(top), "--list", str(tmp_path / "walks.jsonl")])


def test_the_part_never_changes_and_about_a_fifth_is_for_the_test():
    n = sum(stock.part(f"explore-{k}") == "test" for k in range(1000))
    assert 150 < n < 250 and stock.part("explore-1") == stock.part("explore-1")
