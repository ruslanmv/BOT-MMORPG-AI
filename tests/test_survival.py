"""Survival mode: a fight needs every check, an escape needs one alarm, and an unsteady reading is not a hit."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "survival"))
import arena  # noqa: E402
import survival as sv  # noqa: E402

ON = dict(fight_allowed=True, eyes_passed=True)


def seen(t, **kw):
    kw = {
        "health": 1.0,
        "enemies": [sv.Enemy(0, 8, "small", 0.95)],
        "ways_out": [90, 180, 270],
    } | kw
    return sv.Seen(t, **kw)


def run(mind, n=10, t=0.0, **kw):
    for i in range(n):
        mode = mind.decide(seen(t + i * 0.2, **kw))
    return mode


def test_everything_right_means_look_then_fight():
    m = sv.Survival(sv.Limits(**ON))
    assert m.decide(seen(0)) == sv.LOOK
    assert run(m, t=0.2) == sv.FIGHT


@pytest.mark.parametrize("limits, wrong", [
    ({"fight_allowed": False}, {}),
    ({"eyes_passed": False}, {}),
    ({}, {"health": 0.75}),
    ({}, {"enemies": [sv.Enemy(0, 8, "small", 0.95)] * 3}),
    ({}, {"enemies": [sv.Enemy(0, 8, "strong", 0.95)]}),
    ({}, {"enemies": [sv.Enemy(0, 8)]}),
    ({}, {"enemies": [sv.Enemy(0, 8, "small", 0.6)]}),
    ({}, {"water_near": True}),
    ({}, {"place_known": False}),
    ({}, {"ways_out": [90]}),
])  # fmt: skip
def test_one_no_is_enough_to_walk_around(limits, wrong):
    m = sv.Survival(sv.Limits(**(ON | limits)))
    assert run(m, **wrong) == sv.AVOID and m.why


def test_fighting_is_off_unless_somebody_switches_it_on():
    assert run(sv.Survival()) == sv.AVOID


@pytest.mark.parametrize("alarm", [
    {"health": 0.5},
    {"enemies": [sv.Enemy(0, 8, "small", 0.95)] * 3},
    {"enemies": [sv.Enemy(0, 8, "strong", 0.95)]},
    {"water_near": True},
])  # fmt: skip
def test_one_alarm_ends_a_fight_and_then_it_rests(alarm):
    m = sv.Survival(sv.Limits(**ON))
    assert run(m) == sv.FIGHT
    assert run(m, 3, t=2.0, **alarm) == sv.ESCAPE
    assert run(m, 40, t=3.0, enemies=[]) == sv.EXPLORE
    assert run(m, t=12.0) == sv.AVOID and "resting" in m.why


def test_a_loading_screen_or_no_health_bar_stops_for_a_person():
    m = sv.Survival(sv.Limits(**ON))
    assert m.decide(seen(0, loading=True)) == sv.STOP and m.decide(seen(9)) == sv.STOP
    assert run(sv.Survival(sv.Limits(**ON)), 8, health=None) == sv.STOP


def test_an_unsteady_reading_is_not_a_hit():
    """2026-12-27: a health bar read 1% wrong looked like hits; it ran away from nothing and never fought."""
    m = sv.Survival()
    for i in range(200):
        assert (
            m.decide(seen(i * 0.2, health=0.95 + 0.012 * math.sin(i * 2.3), enemies=[]))
            == sv.EXPLORE
        )


def test_dear_fights_make_it_careful(tmp_path):
    mem = sv.Memory(tmp_path / "costs.json")
    mem.add(0.5, 1, True)
    again = sv.Memory(tmp_path / "costs.json")
    assert again.cost() == 0.5 and run(sv.Survival(sv.Limits(**ON), again)) == sv.AVOID


def test_the_way_out_leads_away_from_the_enemies():
    s = seen(0, enemies=[sv.Enemy(0, 5), sv.Enemy(60, 6)], ways_out=[0, 90, -135])
    assert sv.way_out(s) == -135
    assert sv.way_out(seen(0, ways_out=[])) is None


def test_a_few_made_up_walks():
    rows = [arena.play(i, "survival") for i in range(1, 11)]
    t = arena.table(rows)
    assert t["fainted"] == 0 and t["fights"] > 10
