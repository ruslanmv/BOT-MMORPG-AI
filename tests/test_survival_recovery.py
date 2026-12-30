"""Offline regression cases for the boundary between walking and survival."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(ROOT / d) for d in ("survival", "combat", "outdoor_map")]
import engine  # noqa: E402
import practice as pr  # noqa: E402
import supervisor as sup  # noqa: E402
import team as tm  # noqa: E402


def look(t, health, *, width=50, active=1, down=None, fighter=0.37, **kwargs):
    screen = tm.Screen(active, skill=True, burst=False, can_switch=True)
    for slot in range(1, 5):
        screen.members[slot] = (
            tm.Member()
            if active == slot
            else tm.Member(None, False)
            if down == slot
            else tm.Member(fighter if slot == 1 else 1.0, True)
        )
    boxes = [(0.48, 0.3, 0.48 + width / 1280, 0.31)] if width else []
    return sup.Obs(
        t,
        health=health,
        screen=screen,
        boxes=boxes,
        heading=0,
        ways=[0, 90, 180],
        **kwargs,
    )


@pytest.mark.parametrize(
    "hp,expected",
    [(0.40, sup.SHIELD), (0.37, sup.SHIELD), (0.10, sup.HEAL), (0.09, sup.RETREAT)],
)
def test_a_distant_bar_cannot_block_both_recovery_and_defence(hp, expected):
    s = sup.Supervisor()
    acts = [s.step(look(t, hp)) for t in (0.0, 0.2)]
    assert all(a.do not in ("explore", "hit") for a in acts)
    assert s.state == expected
    assert s.count["threats"] == 1


def test_short_bars_alone_do_not_start_fights_when_healthy():
    s = sup.Supervisor()
    assert all(s.step(look(t, 0.98)).do == "explore" for t in (0.0, 0.2, 0.4))


def test_a_first_low_read_pauses_offence_without_trusting_one_bad_frame():
    s = sup.Supervisor()
    for t in (0.0, 0.2):
        s.step(look(t, 0.72, width=80))
    assert s.step(look(0.4, 0.37, width=80)).do not in (
        "hit",
        "explore",
        "switch",
        "skill",
        "burst",
    )
    assert s.step(look(0.6, 0.37, width=80)).do == "switch"
    assert s.state == sup.SHIELD


def test_a_confirmed_fall_blocks_resume_even_if_the_portrait_recovers():
    s = sup.Supervisor()
    for i in range(75):
        a = s.step(
            look(
                i * 0.2, 1.0, width=80 if i < 8 else 0, down=4 if 3 <= i < 10 else None
            )
        )
        if s.team.count["fell"]:
            assert a.do != "explore"
    assert s.team.count["fell"] == 1
    assert s.state == sup.TAKEOVER
    assert sup.RESUME not in [row.get("to") for row in s.log]


def test_fall_while_walking_pauses_then_hands_off():
    s = sup.Supervisor()
    s.step(look(0.0, 1.0, width=0))
    assert s.step(look(0.2, 1.0, width=0, down=4)).do == "wait"
    assert s.step(look(0.8, 1.0, width=0, down=4)).do == "takeover"


def test_recovery_protects_the_specific_wounded_helper_across_a_switch():
    s = sup.Supervisor()
    act = s.step(look(0.0, 0.28, width=0, active=2, fighter=1.0))
    assert (act.do, act.value) == ("switch", 4)
    o = look(0.2, 1.0, width=0, active=4, fighter=1.0)
    o.screen.members[2] = tm.Member(0.28, True)
    assert s.step(o).do == "skill"
    assert s.team.heal_target == 2


def test_summary_distinguishes_unseen_hp_from_full_health():
    e = engine.Engine(None, None, None)
    assert e.says()["health_samples"] == 0
    e.mind.step(look(0.2, 1.0, width=0))
    r = e.says()
    assert r["health_samples"] == 1 and r["team_up"] == dict.fromkeys(range(1, 5), True)


@pytest.mark.parametrize("name", ["between rocks", "between rocks nobody sees"])
def test_both_rock_scenarios_on_seed_four(name):
    result = pr.scene(name, 4)
    assert result["fell"] == 0 and not result["quiet_end"]


def test_a_failed_shield_switch_cannot_consume_the_whole_healing_window():
    result = pr.play(pr.rough(4072))
    assert result["fell"] == 0 and not result["quiet_end"]


def test_unreadable_recipient_after_switch_cannot_be_forgotten():
    s = sup.Supervisor()
    assert s.step(look(0.0, 0.28, width=0, active=2, fighter=1.0)).value == 4
    for t in (0.2, 0.4, 1.0, 7.0):
        o = look(t, 0.90, width=0, active=4, fighter=1.0)
        o.screen.members[2] = tm.Member(None, True)
        assert s.step(o).do in ("wait", "takeover")
    assert s.state == sup.TAKEOVER


@pytest.mark.parametrize(
    "issue", ["low", "grey", "missing_hp", "missing_party", "frozen", "new_enemy"]
)
def test_finish_does_not_certify_an_unresolved_final_frame(issue):
    now = [0.0]
    s = sup.Supervisor()
    s.step(look(0.0, 0.90, width=0))

    def eyes(t, *args):
        o = look(
            t,
            0.09 if issue == "low" else None if issue == "missing_hp" else 0.90,
            width=80 if issue == "new_enemy" else 0,
            down=4 if issue == "grey" else None,
            fresh=issue != "frozen",
        )
        if issue == "missing_party":
            o.screen = tm.Screen()
        return o

    def sleep(delta):
        now[0] += delta

    hands = engine.Hands(lambda *a, **k: {"ok": True}, sleep)
    e = engine.Engine(eyes, hands, lambda: now[0], mind=s)
    assert e.finish(longest=1.0).startswith("please take over")
    assert s.state == sup.TAKEOVER


def test_a_transient_end_warning_can_clear_before_finish():
    clock = [0.0]
    s = sup.Supervisor()
    s.step(look(0.0, 0.9, width=0))

    def eyes(t, *args):
        return look(t, 0.9, width=0, down=2 if t < 0.1 else None)

    hands = engine.Hands(
        lambda *a, **k: {"ok": True}, lambda dt: clock.__setitem__(0, clock[0] + dt)
    )
    e = engine.Engine(eyes, hands, lambda: clock[0], mind=s)
    assert e.finish(longest=1.0) == "safe"
    assert clock[0] >= 0.1 and s.team.count["fell"] == 0


def test_an_old_weak_track_is_not_a_win_for_a_later_unrelated_hit():
    s = sup.Supervisor()
    s.focus.see(0.0, [(0.96, 0.3, 1.0, 0.31)])
    s.focus.see(0.1, [(0.96, 0.3, 0.97, 0.31)])
    # Another target, centered, just before the old track expires.
    s.focus.see(5.5, [(0.48, 0.35, 0.49, 0.36)])
    o = look(5.5, 0.9, width=0)
    o.screen.skill = False
    s._see(o)
    assert s._engage(o).do == "hit"
    s._see(look(6.2, 0.9, width=0))
    assert not s.beaten


def test_a_recent_hit_on_the_same_visible_weak_target_still_counts():
    s = sup.Supervisor()
    s.focus.see(0.0, [(0.48, 0.3, 0.53, 0.31)])
    s.focus.see(0.1, [(0.48, 0.3, 0.49, 0.31)])
    o = look(0.1, 0.9, width=0)
    o.screen.skill = False
    s._see(o)
    assert s._engage(o).do == "hit"
    s._see(look(1.7, 0.9, width=0))
    assert s.beaten


def test_a_grey_portrait_cannot_hide_an_approaching_threat_during_confirmation():
    # A short bar can disappear before the member-down debounce finishes.
    world = pr.rough(5184)
    result = pr.play(world)
    assert result["fell"] == 0
    assert result["left"] == 0
    assert result["end"].startswith("please take over")
    assert sup.RESUME not in result["states"]
