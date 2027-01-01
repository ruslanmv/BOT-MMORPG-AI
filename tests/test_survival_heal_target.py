"""One healing attempt belongs to one slot, including across switches and lost frames."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "survival"))
import team as tm  # noqa: E402


def _screen(active=4, *, keqing=0.37, jean=0.65, ready=False):
    screen = tm.Screen(active, skill=ready, burst=ready, can_switch=True)
    for slot, hp in enumerate((keqing, jean, 0.9, 0.85), 1):
        screen.members[slot] = (
            tm.Member() if active == slot else tm.Member(hp, hp is not None)
        )
    return screen


def test_a_different_member_healing_never_satisfies_the_legacy_call():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0)
    team.see(0.4, _screen(jean=0.70), 0.85)
    assert team.count["used"] == 1
    assert team.count["healed"] == 0
    team.see(4.5, _screen(jean=0.85), 0.95)
    assert team.count["heal_failed"] == 1
    assert team.log[-1]["target"] == 1


def test_the_requested_recipient_takes_priority_over_the_lowest_bar():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0, target=2)
    assert team.heal_target == 2
    team.see(0.2, _screen(keqing=0.8), 0.9)
    assert team.count["healed"] == 0 and team.heal_target == 2
    team.see(0.4, _screen(jean=0.7), 0.9)
    team.see(0.6, _screen(jean=0.9), 0.9)
    assert team.count["healed"] == 1 and team.heal_target is None
    assert team.log[-1]["target"] == 2


def test_delayed_heal_keeps_its_target_across_a_switch_and_unreadable_hp():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("e", 0, target=1)
    team.see(0.2, _screen(), 0.95)
    assert not team.busy() and not team.heals(0.2)
    team.use("q", 0.3, target=2)  # cannot replace an outstanding heal
    assert team.heal_target == 1 and not team.busy()
    team.switch(1, 0.4)
    team.see(0.6, _screen(1), None)
    team.see(0.8, _screen(1), 0.39)
    assert team.count["healed"] == 0 and team.heal_target == 1
    team.see(1.0, _screen(1), 0.45)
    assert team.count["healed"] == 1 and team.heal_target is None
    assert team.count["heal_failed"] == 0


@pytest.mark.parametrize("missing", ["baseline", "portrait", "screen", "late"])
def test_a_heal_needs_fresh_evidence_on_both_sides_of_the_cast(missing):
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    before = _screen(ready=True)
    if missing == "baseline":
        del before.members[1]  # the previous frame cannot provide the baseline
    team.see(0.2, before, 0.85)
    team.use("q", 0.2, target=1)
    team.see(0.4, _screen(), 0.85)
    check = _screen(keqing=0.9)
    if missing == "portrait":
        del check.members[1]
    elif missing == "screen":
        check = tm.Screen()
    if missing != "late":
        team.see(1.0, check, 0.9)
    team.see(4.5, check, 0.9)
    assert team.count["heal_failed"] == 1 and team.heal_target is None
    team.see(5.0, _screen(keqing=0.9), 0.95)
    assert team.count["healed"] == 0 and team.count["heal_failed"] == 1


def test_a_burst_that_hides_the_team_list_is_confirmed_when_the_list_is_back():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0, target=1)
    for t in (0.3, 1.7, 2.6):
        team.see(t, tm.Screen(), None)
        assert team.busy()
    team.see(2.8, _screen(), 0.85)
    assert team.count["used"] == 1 and team.count["use_failed"] == 0
    assert team.heal_target == 1 and not team.ready(4, "q", 2.8)
    team.see(3.2, _screen(keqing=0.6), 0.85)
    assert team.count["healed"] == 1


@pytest.mark.parametrize("hidden", [True, False])
def test_a_burst_that_is_still_ready_afterwards_did_not_go_off(hidden):
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0, target=1)
    if hidden:
        team.see(0.3, tm.Screen(), None)
    team.see(1.7, _screen(ready=True), 0.85)
    assert team.count["use_failed"] == 1 and not team.busy()


@pytest.mark.parametrize("key,wait", [("e", 2.0), ("q", 4.5)])
def test_missing_cast_confirmation_times_out_even_with_no_team_list(key, wait):
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use(key, 0, target=1)
    team.see(wait, tm.Screen(), None)
    assert team.count["use_failed"] == 1
    assert team.heal_target is None and not team.busy()
    assert team.count["used"] == team.count["healed"] == 0


def test_a_failed_heal_does_not_replace_the_next_baseline():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0, target=1)
    team.see(0.2, _screen(), 0.85)
    team.see(4.5, _screen(), 0.85)
    assert team.count["heal_failed"] == 1
    # Another cast after the cooldown. Keqing has recovered a little meanwhile.
    team.see(21, _screen(ready=True, keqing=0.5), 0.85)
    assert team.ready(4, "q", 21)
    team.use("q", 21, target=1)
    team.see(21.2, _screen(keqing=0.5), 0.85)
    assert team.count["healed"] == 0
    team.see(21.4, _screen(keqing=0.6), 0.85)
    assert team.count["healed"] == team.count["heal_failed"] == 1
    assert team.log[-1]["before"] == 0.5 and team.log[-1]["after"] == 0.6


def test_unknown_active_slot_never_claims_an_ability_is_ready():
    team = tm.Team()
    team.see(0, _screen(ready=True), 0.85)
    team.use("q", 0, target=1)
    team.see(0.1, tm.Screen(), None)
    assert not team.ready(None, "q", 0.1)


def test_lost_team_list_cannot_keep_a_switch_busy_forever():
    team = tm.Team()
    team.see(0, _screen(), 0.85)
    team.switch(1, 0)
    team.see(0.3, tm.Screen(), None)
    assert team.busy()
    team.see(0.9, tm.Screen(), None)
    assert not team.busy() and team.count["switch_failed"] == 1
    team.see(1.0, _screen(1), 0.37)
    assert team.count["switched"] == 0


@pytest.mark.parametrize("gap", ["portrait", "screen", "slot"])
def test_unknown_portrait_breaks_the_grey_streak(gap):
    team = tm.Team()
    team.see(0, _screen(), 0.85)
    grey = _screen(keqing=None)
    team.see(0.1, grey, 0.85)
    uncertain = tm.Screen() if gap == "screen" else _screen()
    if gap == "portrait":
        uncertain.members[1] = tm.Member()
    if gap == "slot":
        del uncertain.members[1]
    team.see(1.0, uncertain, None)
    team.see(1.5, grey, 0.85)
    assert team.count["fell"] == 0
    team.see(2.1, grey, 0.85)
    assert team.count["fell"] == 1
