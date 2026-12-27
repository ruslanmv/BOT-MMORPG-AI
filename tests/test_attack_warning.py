import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "attack_warning"
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
from judge import Judge, Signs, sidestep  # noqa: E402


def walk(j, healths, t0=0.0, **signs):
    return [j.look(Signs(t0 + 0.2 * i, h, **signs)) for i, h in enumerate(healths)]


def test_hurt_beside_an_enemy_is_an_attack_within_half_a_second():
    j = Judge()
    walk(j, [0.9] * 5, bars=[-20.0])
    a = walk(j, [0.84, 0.84, 0.84], 1.0, bars=[-20.0])
    assert a[1].attacked and a[1].keep_moving and a[1].side == -20.0 and not a[1].unseen
    assert a[1].since == 1.2


def test_one_wrong_reading_an_unread_bar_or_a_healing_says_nothing():
    j = Judge()
    a = walk(j, [0.9, 0.9, 0.2, 0.9, None, 0.9, 1.0, 1.0, 0.99], bars=[10.0])
    assert not any(x.attacked or x.keep_moving for x in a)


def test_a_fall_only_keeps_her_moving():
    j = Judge()
    a = walk(j, [0.9] * 5 + [0.6] * 30)
    assert a[6].keep_moving and not any(x.attacked for x in a)
    assert not a[-1].keep_moving


def test_rain_beside_a_harmless_enemy_is_no_attack():
    a = walk(Judge(), [0.9] * 40, bars=[30.0], status=True)
    assert not any(x.attacked or x.keep_moving for x in a)


def test_the_mark_must_point_at_the_bar():
    assert not walk(Judge(), [0.9] * 5, bars=[30.0], marker=-120.0)[-1].attacked
    a = walk(Judge(), [0.9] * 5, bars=[30.0], marker=20.0)[-1]
    assert a.attacked and a.side == 20.0


def test_hurt_again_and_again_with_nobody_in_sight():
    a = walk(Judge(), [0.9] * 4 + [0.85] * 6 + [0.8] * 4)
    assert a[-1].attacked and a[-1].unseen and a[-1].side is None


def test_it_ends_after_three_quiet_seconds():
    j = Judge()
    walk(j, [0.9, 0.9, 0.8, 0.8], bars=[0.0])
    a = walk(j, [0.8] * 40, 0.8)
    assert a[0].attacked and not a[-1].attacked


def test_what_was_seen_turns_with_the_camera():
    j = Judge()
    walk(j, [0.9, 0.9], marker=40.0)
    j.turned(40)
    assert j.look(Signs(0.6, 0.9)).side == 0.0


def test_sidestep_never_goes_at_the_enemy_and_does_not_swing():
    ways = [-180, -135, -90, -45, 0, 45, 90, 135]
    for side in range(-180, 180, 15):
        w = sidestep(side, ways)
        assert abs((w - side + 180) % 360 - 180) >= 60
        assert sidestep(side, ways, now=w) == w
    assert sidestep(None, ways) in (-45, 45, -90, 90, 0)
    assert sidestep(10, []) is None


def test_made_up_minutes_with_health_and_bars_alone():
    class Moving(Judge):
        def look(self, s):
            return super().look(s).keep_moving

    class Surely(Judge):
        def look(self, s):
            a = super().look(s)
            return a.attacked and not a.unseen

    r = bench.score(Moving, range(201, 211), ())
    assert r["missed"] == 0 and r["seconds_after_first_hit"]["9 of 10"] <= 0.5
    assert bench.score(Surely, range(201, 211), ())["false_in_100_calm_minutes"] <= 5
