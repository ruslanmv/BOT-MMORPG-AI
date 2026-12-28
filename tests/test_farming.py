"""The farming round and the comparison of two ways of fighting."""

import itertools
import json
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
for d in ("farming", "fight_school"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / d))
import compare  # noqa: E402
import farming as fm  # noqa: E402

LINE = [(x, 0.0) for x in range(0, 201, 2)]


def spots(*xs):
    return [{"item": f"i{x}", "pos": [x, 1]} for x in xs]


def walk(f, pos, seconds=400, wall=None):
    """A walker that goes where it is told; returns where it has been."""
    pos, seen, t = np.array(pos, float), [], 0.0
    while t < seconds and (g := f.next_target(t, pos)) is not None:
        d = np.linalg.norm(g - pos)
        q = pos + (g - pos) / max(d, 1e-9) * min(1.0, d)
        if wall is None or not wall(q):
            pos = q
        t += 0.5
        seen.append(pos.copy())
        if f.at_goal and np.linalg.norm(pos - f.goal["pos"]) < 2:
            f.arrived()
    return seen


def test_it_collects_all_and_ends():
    f = fm.Farm(LINE, spots=spots(40, 90, 150))
    assert f.start(0, (0, 0), 5)["ok"]
    walk(f, (0, 0))
    assert sorted(f.got) == ["i150", "i40", "i90"] and f.next_target(1, (0, 0)) is None


def test_too_few_places_is_said():
    r = fm.Farm(LINE, spots=spots(40, 90)).start(0, (0, 0), 5)
    assert not r["ok"] and "needs" in r["why"]


def test_a_thing_away_from_her_trails_is_left_out():
    f = fm.Farm(LINE, spots=[*spots(40, 90, 150), {"item": "far", "pos": [90, 60]}])
    assert [s["item"] for s in f.no_way] == ["far"]


def test_nobody_walked_between_two_runs():
    f = fm.Farm(
        [*LINE, *[(x, 100.0) for x in range(0, 201, 2)]],
        starts=[0, len(LINE)],
        spots=[{"item": "b", "pos": [x, 100]} for x in (10, 50, 90)],
    )
    assert not f.start(0, (0, 0), 5)["ok"]


def test_she_stays_on_her_trail_round_a_corner():
    trail = [(x, 0.0) for x in range(0, 101, 2)] + [
        (100.0, y) for y in range(2, 101, 2)
    ]
    f = fm.Farm(trail, spots=[{"item": "a", "pos": [100, y]} for y in (60, 80, 99)])
    f.start(0, (0, 0), 5)
    for p in walk(f, (0, 0)):
        assert min(np.linalg.norm(np.array(trail) - p, axis=1)) < 6
    assert len(f.got) == 3


def test_a_shut_way_does_not_hold_her_for_ever():
    f = fm.Farm(LINE, spots=spots(20, 30, 40, 150))
    f.start(0, (0, 0), 6)
    walk(f, (0, 0), 360, wall=lambda q: q[0] > 100)
    assert len(f.got) == 3 and f.lost


def test_the_order_is_near_the_best():
    r = np.random.default_rng(3)
    for _ in range(5):
        p = r.uniform(0, 100, (7, 2))
        d = np.linalg.norm(p[:, None] - p[None], axis=2).tolist()
        o = fm.best_round(d, math.inf, 1)
        best = min(fm.length(q, d) for q in itertools.permutations(range(1, 7)))
        assert len(o) == 6 and fm.length(o, d) <= 1.05 * best


@pytest.mark.skipif(
    not (
        Path(__file__).resolve().parents[1] / "devtools/genshin_finder/items.json"
    ).exists(),
    reason="item list not built on this computer",
)
def test_from_a_saved_map(tmp_path):
    m = tmp_path / "m.json"
    m.write_text(json.dumps({"visited": LINE, "walls": []}))
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "devtools" / "genshin_finder")
    )
    import finder

    if not (finder.HERE / "items.json").exists():
        pytest.skip("item list not built on this computer")
    p = finder.Places(tmp_path / ".dev-data")
    name = next(
        k
        for k, v in finder.items().items()
        if v["back_after_h"] and v["back_after_h"] > 24
    )
    for x in (20, 60, 100, 140):
        p.note(name, "m", (x, 0), taken=x == 60, now=1000)
    f = fm.from_map(m, p, "m", [name], 2000)
    assert sorted(s["pos"][0] for s in f.spots) == [20, 100, 140]


def fights(n, today, focus):
    rows = []
    for _ in range(2 * n):
        w = compare.turn(rows)
        rows.append(
            {
                "place": "a",
                "way": w,
                "won": True,
                "lost": today if w == "today" else focus,
            }
        )
    return rows


def test_the_ways_take_turns_and_who_begins_changes():
    assert [r["way"] for r in fights(2, 0, 0)] == ["today", "focus", "focus", "today"]


def test_no_winner_before_all_pairs_and_none_without_a_difference():
    assert not compare.judge(fights(10, 0.5, 0.1))["stop"]
    assert compare.judge(fights(20, 0.2, 0.2))["better"] is None
    assert compare.judge(fights(20, 0.4, 0.1))["better"] == "focus"


def test_it_stops_when_one_way_hurts_her_badly():
    assert "badly hurt" in compare.judge(fights(3, 0.1, 0.9))["say"]


def test_a_mixed_log_is_refused():
    assert not compare.judge([{"place": "a", "way": "focus", "won": True, "lost": 0}])[
        "ok"
    ]
