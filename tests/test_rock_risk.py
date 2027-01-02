"""Numerical checks only. The real game is never started."""

import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map"))
import rock_risk as rr  # noqa: E402
from checks import rock_risk_compare as practice  # noqa: E402


def memory():
    return rr.RiskMap("test-area", rr.Rates(0.9, 0.30))


def test_log_odds_are_calibrated_and_duplicate_views_do_not_stack():
    m = memory()
    p = (1, 0)
    view = {p: (True, None)}
    for x in range(4):
        m.observe((x, 0), view)
    odds = 0.12 / 0.88 * 3
    assert m.prob[p] == pytest.approx((odds / (1 + odds), 0.06))
    m.observe((0, -8), view)
    assert m.prob[p][0] == pytest.approx(odds * 3 / (1 + odds * 3))
    m.observe((8, 0), {})
    m.observe((0, 8), view)
    assert m.prob[p] == (0, 0)


def test_reloading_does_not_duplicate_a_look_or_lose_contacts(tmp_path):
    p = tmp_path / "area.json"
    m = memory()
    view = {(1, 0): (True, False), (2, 0): (False, None)}
    m.observe((0, 0), view)
    m.add((0, 0), 90, bump=True)
    m.add((24, 16), 0)
    m.save(p)
    restored = rr.RiskMap.load(p, m.area, m.rates)
    restored.observe((0, 0), view)
    assert restored.prob == m.prob
    assert restored.prob[1, 0] == (1, 0)
    assert restored.danger((24, 16), 0) and not restored.danger((0, 0), 90)
    with pytest.raises(ValueError):
        rr.RiskMap.load(p, "elsewhere", m.rates)


@pytest.mark.parametrize("kind", ["blocked", "map", "risk"])
def test_open_ground_then_a_failed_direction(kind):
    m = rr.Blocked() if kind == "blocked" else memory()

    def pick():
        return rr.plan(m, (0, 0), (32, 0), 90, {}, risk=kind == "risk")

    assert pick().way == 90
    m.add((0, 0), 90, bump=True)
    step = pick()
    assert step and not m.blocked((0, 0), step.way)


def test_a_diagonal_bump_does_not_close_the_target_cell():
    m = memory()
    m.add((0, 0), 45, bump=True)
    assert (1, -1) not in m.contacts
    assert m.blocked((0, 0), 45)
    step = rr.plan(m, (0, 0), (8, -8), 0, {}, risk=True)
    assert step is not None and step.way != 45
    m.add((0, 0), 90, bump=True)
    assert (1, 0) in m.contacts


def test_no_corner_cut_and_brake_before_a_turn_next_to_an_edge():
    m = memory()
    step = rr.plan(m, (0, 0), (16, -16), 90, {(1, 0): (False, True)}, risk=True)
    assert step.way == 0 and step.brake
    assert not rr.plan(
        m, (0, 0), (16, -16), 0, {(1, 0): (False, True)}, risk=True
    ).brake


def test_enclosed_or_arrived_means_hold():
    m = memory()
    for angle in range(0, 360, 45):
        m.add((0, 0), angle, bump=True)
    assert rr.plan(m, (0, 0), (40, 0), 0, {}, risk=True) is None
    assert rr.plan(m, (0, 0), (0, 0), 0, {}) is None


@pytest.mark.parametrize(
    "hit,alarm", [(0.8, 0.8), (1.0, 0.3), (0.5, 0.0), (math.nan, 0.2)]
)
def test_reject_unusable_area_rates(hit, alarm):
    with pytest.raises(ValueError):
        rr.Rates(hit, alarm)


def test_missing_channel_can_be_completed_without_changing_a_reading():
    m = memory()
    m.observe((0, 0), {(1, 0): (True, None)})
    before = m.prob[1, 0]
    m.observe((0, 0), {(1, 0): (False, False)})
    assert m.prob[1, 0][0] == before[0] and m.prob[1, 0][1] < before[1]


def test_confirmation_outweighs_a_shortcut_and_walked_ground_wins():
    m = rr.RiskMap(1, rr.Rates(0.999, 0.001))
    view = {(1, 0): (True, False)}
    assert rr.plan(m, (0, 0), (8, 0), 90, view, risk=True) is not None
    m.observe((0, 8), view)
    assert rr.plan(m, (0, 0), (8, 0), 90, view, risk=True) is None
    m.add((0, 0), 90, bump=True)
    rr.plan(m, (8, 0), (8, 0), 0, {})
    assert (1, 0) not in m.contacts and m.prob[1, 0] == (0, 0)


def test_risk_prices_a_possible_fall_before_binary_confirmation():
    view = {(1, 0): (False, True)}
    assert rr.plan(memory(), (0, 0), (24, 0), 90, view).way == 90
    assert rr.plan(memory(), (0, 0), (24, 0), 90, view, risk=True).way != 90


def test_area_rates_and_repeatability_on_practice_land():
    assert tuple(map(sum, zip(*practice.COUNTS))) == (156, 173, 250, 3750)
    sparse = practice.rates_for(7, "measured")
    assert sparse.found == pytest.approx(157 / 175)
    assert sparse.false_alarm == pytest.approx(1 / 303)
    assert practice.trial((1, "measured")) == practice.trial((1, "measured"))
