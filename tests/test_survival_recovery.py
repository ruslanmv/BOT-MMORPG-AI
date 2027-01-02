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


@pytest.mark.parametrize("open_path", [True, False])
def test_repeated_arrow_without_target_breaks_the_camera_loop(open_path):
    s = sup.Supervisor()
    actions = []
    for i in range(32):
        obs = look(i * 0.5, 0.95 - i * 0.004, width=0, arrows=[60])
        obs.ways = [90] if open_path else []
        actions.append(s.step(obs))
    moves = [a for a in actions if a.do in ("go", "dash", "sprint")]
    assert not any(a.do == "go" for a in actions[:10])
    assert bool(moves) == open_path
    assert all(a.value == 90 for a in moves)
    assert not any(a.do == "hit" for a in actions)
    assert s.count["won"] == 0


def test_unseen_threat_exit_then_verified_resume():
    s = sup.Supervisor()
    moves = []
    for i in range(60):
        obs = look(i * 0.5, 0.95, width=0, arrows=[0] if i < 34 else [])
        act = s.step(obs)
        if act.do == "sprint":
            moves.append(act.value)
        if i < 34 and i > 2:
            assert act.do != "explore"
    assert len(moves) >= 5 and set(moves) == {180}
    assert s.state == sup.EXPLORE and s.count["won"] == 0


def test_persistent_unseen_threat_never_claims_safety():
    s = sup.Supervisor()
    for i in range(100):
        obs = look(i * 0.5, 0.95, width=0, arrows=[0])
        obs.ways = []
        assert s.step(obs).do not in ("go", "sprint", "dash", "hit")
    assert s.state == sup.TAKEOVER


def test_blocked_retreat_preserves_takeover_when_search_times_out():
    s = sup.Supervisor()
    s.state = sup.RETREAT
    s.fled_at = s.search_since = 0.0
    s.leaving_since = s.last_exit_look = 12.0
    s.swapped = True
    s.sign_at = 43.0
    s.team.until = {(slot, key): 48.0 for slot in (2, 3, 4) for key in ("e", "q")}
    obs = look(43.0, 0.95, width=0, arrows=[90])
    obs.ways = []
    assert s.step(obs).do == "takeover"
    assert s.state == sup.TAKEOVER
    assert s.step(look(43.5, 0.95, width=0)).do == "takeover"


def test_pursuer_with_only_a_short_bar_after_retreat():
    result = pr.scene("health 9 %", 3)
    assert result["end"] == "safe" and result["left"] == 0
    assert not (result["fell"] or result["false_win"] or result["quiet_end"])


@pytest.mark.parametrize("second", ["match", "late", "off_axis", "missing", "frozen"])
def test_look_back_requires_two_matching_short_bars(second):
    s = sup.Supervisor()
    for i in range(38):
        act = s.step(look(i * 0.5, 0.95, width=0, arrows=[90]))
    assert act.why == "check behind while leaving"
    bar = (0.44, 0.4, 0.46, 0.41)
    assert s.step(look(18.7, 0.95, width=0, short=[bar])).do == "sprint"
    assert not s.focus.foes
    sample = [] if second == "missing" else [bar]
    if second == "off_axis":
        sample = [(0.8, 0.4, 0.82, 0.41)]
    when = 19.8 if second == "late" else 18.9
    act = s.step(look(when, 0.95, width=0, short=sample, fresh=second != "frozen"))
    assert bool(s.focus.foes) == (second == "match")
    if second != "match":
        assert act.do in ("sprint", "wait")
    assert s.count["won"] == 0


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


@pytest.mark.parametrize("hardest,wanted", [(0.0, 1), (0.35, 3)])
def test_a_heal_under_way_brings_its_recipient_back_in_combat(hardest, wanted):
    """Barbara's skill heals whoever is in front. A recipient one hit from falling stays away."""
    s = sup.Supervisor()
    s.step(look(0.0, 0.9, active=4))
    s.team.use("e", 0.0, target=1)
    gone = look(0.4, 0.9, active=4)
    gone.screen.skill = False
    s.team.see(0.4, gone.screen, 0.9)
    assert s.team.healing and s.team.heal_target == 1
    s.hardest = hardest
    assert s._who(1.5) == wanted
    s.team.active, s.hp = 1, 0.37  # once in front she is not sent away again
    assert s._who(3.0) == wanted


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


@pytest.mark.parametrize(
    "case", ["recover", "hidden", "one", "frozen", "lost_hp", "persistent", "refused"]
)
def test_end_climb_needs_two_fresh_controls_and_a_visible_party(case):
    clock, movements = [0.0], []

    def eyes(t, refused, *_):
        if case == "recover" and movements:
            return look(t, 0.99, width=0)
        o = look(t, None if case == "lost_hp" else 0.99, width=0, refused=refused)
        o.screen.can_switch = False
        o.on_foot = case == "hidden"
        o.screen.climbing = case != "hidden" and (case != "one" or t == 0)
        o.fresh = case != "frozen" or t == 0
        for i in (2, 3, 4):
            o.screen.members[i] = tm.Member()
        return o

    def send(action, **kw):
        if kw.get("keys"):
            movements.append((clock[0], kw["keys"], kw["seconds"]))
            return {"ok": case != "refused"}
        return {"ok": True}

    hands = engine.Hands(send, lambda dt: clock.__setitem__(0, clock[0] + dt))
    e = engine.Engine(eyes, hands, lambda: clock[0])
    assert (e.finish(longest=8) == "safe") == (case == "recover")
    assert len(movements) == {"recover": 1, "persistent": 3, "refused": 1}.get(case, 0)
    assert all(t > 0 and k == "s" and duration == 0.5 for t, k, duration in movements)


def test_climb_controls_need_both_keycaps_and_the_x():
    import numpy as np

    frame = np.zeros((1080, 1920, 3), np.uint8)
    frame[1027:1052, 1595:1625] = 255
    frame[1027:1052, 1683:1747] = 255
    frame[1034:1044, 1696:1734] = 0
    assert not tm.climb_controls(frame)
    for i in range(13):
        for x in (1605 + round(i * 0.72), 1614 - round(i * 0.72)):
            frame[1032 + i, x - 1 : x + 3] = 0
    assert tm.climb_controls(frame)
    frame[1027:1052, 1683:1747] = 0
    assert not tm.climb_controls(frame)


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


@pytest.mark.parametrize("cast", [True, False])
def test_jean_attacking_is_still_checked_for_cast_but_never_for_healing(cast):
    s = sup.Supervisor()
    s.state = sup.ENGAGE
    o = look(1, 0.993, active=2, fighter=1.0)
    o.screen.burst = True
    s._see(o)
    assert s.focus.choose() is not None
    s.focus.hits = s.focus.TOUGH_HITS
    assert s._engage(o).do == "burst"
    assert s.team.heal_target is None
    for t in (1.3, 6):
        frame = look(t, 0.993, active=2, fighter=1.0)
        frame.screen.burst = not cast
        s._see(frame)
    assert s.team.count["used"] == int(cast)
    assert s.team.count["use_failed"] == int(not cast)
    assert s.team.count["heal_failed"] == s.team.count["healed"] == 0
    if cast:
        assert s.team.until[2, "q"] > 6


def test_jean_healing_still_requires_the_intended_member_to_gain_health():
    s = sup.Supervisor()
    o = look(1, 0.993, active=2, fighter=0.28)
    o.screen.burst = True
    s._see(o)
    assert s._press(o, "q", "heal", target=1).do == "burst"
    assert s.team.heal_target == 1
    for t in (1.3, 6):
        s._see(look(t, 0.993, active=2, fighter=0.28))
    assert s.team.count["heal_failed"] == 1
    assert s.team.count["healed"] == 0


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


@pytest.mark.parametrize("before,actual", [(350, 12), (90, 0), (12, -14)])
def test_target_survives_partial_or_failed_turn(before, actual):
    s = sup.Supervisor()
    s.state = sup.FACE
    requested = 30 if actual >= 0 else -30

    def at(degrees):
        x = 0.475 + degrees / 80
        return (x, 0.3, x + 0.05, 0.31)

    s.focus.see(0, [at(requested)])
    target = s.focus.choose()
    s._turn(requested, "face the enemy")
    s.turner.ask(requested, before)
    obs = look(0.3, 0.99, seen_heading=(before + actual) % 360)
    obs.boxes = [at(requested - actual)]
    s._see(obs)
    assert list(s.focus.foes) == [target.id] and target.looks == 2
    assert target.bearing == pytest.approx(requested - actual)
    assert s.tracking["corrected"] == 1


def test_a_second_bar_does_not_hide_the_wounded_enemy():
    s = sup.Supervisor()
    s.state = sup.ENGAGE
    strong = (0.77, 0.3, 0.83, 0.31)
    weak = (0.48, 0.3, 0.495, 0.31)
    for t in (0, 0.2):
        s.focus.see(t, [(0.48, 0.3, 0.53, 0.31)])
    target = s.focus.choose()
    obs = look(0.4, 0.99, short=[weak, (0.10, 0.3, 0.11, 0.31)])
    obs.boxes = [strong]
    s._see(obs)
    assert s.focus.choose() is target and target.life == pytest.approx(0.3)
    assert len(s.focus.foes) == 2 and s.tracking["short"] == 1
    assert not s.focus.continue_target(0.6, [strong], [weak, weak])
    assert not s.focus.continue_target(0.6, [weak], [weak])
    assert not s.focus.continue_target(2.0, [strong], [weak])
    assert not s.beaten


@pytest.mark.parametrize("issue", ["clear", "lost", "low", "blocked", "arrow", "blind"])
def test_forward_combat_steps_require_a_visible_target_and_clear_way(issue):
    s = sup.Supervisor()
    s.state = sup.ENGAGE
    s._see(look(0, 0.98, width=80))
    o = look(0.3, 0.98, width=0 if issue == "lost" else 80)
    o.ways = [90] if issue == "blocked" else [9]
    o.screen.skill = False
    if issue == "arrow":
        o.arrows = [100]
    if issue == "low":
        o.health = 0.35
    if issue == "blind":
        o.health = None
    s._see(o)
    s.useless = 3
    a = s._engage(o)
    assert (a.do == "go" and a.value == 9) == (issue == "clear")
    assert s.tracking["approach"] == int(issue == "clear")


def test_strike_back_after_dodging_a_close_attack_instead_of_running_past():
    s = sup.Supervisor()
    s.state = sup.ENGAGE
    for now in (0.0, 0.3):
        o = look(now, 0.95, width=80)
        o.screen.skill = False
        s._see(o)
        s.focus.choose()
    s.useless = 3
    s.hurt_at = s.focus.dashed = 0.2
    assert s._engage(o).do == "hit"


def test_one_step_then_attack_again_instead_of_five_forward_steps():
    s = sup.Supervisor()
    s.state = sup.ENGAGE
    s._see(look(0, 0.98, width=80))
    for now in (0.25, 0.5):
        o = look(now, 0.98, width=80)
        o.screen.skill = False
        s._see(o)
        if now == 0.25:
            s.useless = 3
            assert s._engage(o).do == "go"
        else:
            assert s._engage(o).do == "hit"


def test_a_grey_portrait_cannot_hide_an_approaching_threat_during_confirmation():
    # A short bar can disappear before the member-down debounce finishes.
    world = pr.rough(5184)
    result = pr.play(world)
    assert result["fell"] == 0
    assert result["left"] == 0
    assert result["end"].startswith("please take over")
    assert sup.RESUME not in result["states"]
