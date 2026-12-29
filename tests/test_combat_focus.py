import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "combat"
sys.path.insert(0, str(HERE))
import ring  # noqa: E402
from focus import VIEW, Focus  # noqa: E402

FULL = 50 / 1280
WAYS = list(range(-180, 180, 45))


def bar(degrees, life=1.0):
    left = degrees / VIEW + 0.5 - FULL / 2
    return (left, 0.4, left + FULL * life, 0.406)


def test_the_weakest_is_the_target_and_stays_it():
    f = Focus(FULL)
    f.see(0.0, [bar(-10, 0.9), bar(12, 0.6)])
    assert f.choose().bearing > 5
    f.see(
        0.2, [bar(-10, 0.5), bar(12, 0.6)]
    )  # the other one is a little weaker now: no change
    assert f.choose().bearing > 5
    f.see(
        0.4, [bar(-10, 0.2), bar(12, 0.6)]
    )  # nearly beaten and close to the line of sight: finish it
    assert f.choose().bearing < 0


def test_the_bearing_does_not_move_while_the_bar_runs_empty():
    f = Focus(FULL)
    for i, life in enumerate((1.0, 0.8, 0.5)):
        f.see(0.2 * i, [bar(5, life)])
    assert (
        len(f.foes) == 1
        and abs(f.choose().bearing - 5) < 0.5
        and abs(f.choose().life - 0.5) < 0.01
    )


def test_short_bars_count_only_where_an_enemy_is_known():
    f = Focus(FULL)
    assert f.near([bar(0, 0.2)]) == []
    f.see(0.0, [bar(0, 0.8)])
    f.see(0.2, [bar(0, 0.6)])
    assert f.near([bar(1, 0.2), bar(30, 0.2)]) == [bar(1, 0.2)]


def test_hit_means_dash_back_and_not_twice_at_once():
    f = Focus(FULL)
    f.see(0.0, [bar(0), bar(20)])
    assert f.act(0.0, True, WAYS) == ("dash", -180)
    assert f.act(0.4, True, WAYS)[0] != "dash"
    f.see(1.3, [bar(0)])
    assert f.act(1.3, True, [0])[0] in ("dash", "hit")
    assert Focus(FULL).act(0.0, True, [])[0] == "search"


def test_turn_then_close_in_then_skill_then_hit():
    f = Focus(FULL)
    f.see(0.0, [bar(30)])
    do, v = f.act(0.0, False, WAYS)
    assert do == "turn" and 28 <= v <= 32
    f.turned(v)
    f.see(0.2, [bar(0)])
    assert f.act(0.2, False, WAYS, close=False) == ("walk", 0)
    assert f.act(0.3, False, WAYS, skill=True) == ("skill", 0)
    assert f.act(0.4, False, WAYS) == ("hit", 0)


def test_enemies_on_both_sides_are_brought_to_one_side():
    f = Focus(FULL)
    f.see(0.0, [bar(35)])
    f.turned(120)
    f.see(0.2, [bar(30)])
    do, way = f.act(0.2, False, WAYS)
    assert do == "walk" and all(
        abs((way - x.bearing + 180) % 360 - 180) >= 40 for x in f.foes.values()
    )


def test_a_weak_enemy_whose_bar_is_gone_is_finished():
    f = Focus(FULL)
    for i in range(3):
        f.see(0.2 * i, [bar(0, 0.4)])
        f.act(0.2 * i, False, WAYS)
    f.see(2.5, [])
    assert [f.act(2.5 + i, False, WAYS)[0] for i in range(5)] == ["hit"] * 4 + [
        "search"
    ]


def test_better_than_today_in_made_up_fights():
    new, old = (
        ring.table(ring.focus, range(41, 51)),
        ring.table(lambda w: ring.today(w, short=0.0), range(41, 51)),
    )
    for g in ring.GROUPS:
        assert (
            new[g]["won"] >= max(0.8, old[g]["won"])
            and new[g]["health_lost"] < old[g]["health_lost"]
        )
