"""The memory of enemy camps and the choice of the next one (devtools/outdoor_map/camps.py). No game, made-up camps."""

import json
import sys
from pathlib import Path

import pytest

OM = Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map"
sys.path[:0] = [str(OM), str(OM / "checks")]
import camps as c  # noqa: E402

H = c.HOUR
READY = {"waypoint_ok": True, "way_back_ok": True, "route": [[0, 0], [9, 0]]}


def camp(m, id="a", region="Springvale", pin="upper", **k):
    return m.add(id, region, pin, **(READY | k))


def test_a_timer_makes_it_worth_a_look_but_never_available():
    m = c.Camps()
    a = camp(m)
    assert a.state(0) == c.UNKNOWN and m.next(0)["camp"] is None
    assert m.saw(a, 0, [31, 31], 2) and a.state(60) == c.AVAILABLE
    m.cleared(a, 100)
    assert a.state(200) == c.CLEARED and m.next(200)["camp"] is None
    assert m.next(200)["look_again_at"] == 100 + c.FIRST_REVIEW_S
    late = 100 + c.FIRST_REVIEW_S
    assert a.state(late) == c.WAITING and a.state(late + 1000 * H) == c.WAITING
    assert m.next(late)["camp"] == "a"
    m.saw(a, late + 5, [31, 31])
    assert a.state(late + 6) == c.AVAILABLE and (a.looks_again, a.found_again) == (1, 1)
    assert (
        a.state(late + 5 + c.FRESH_S + 1) == c.WAITING
    )  # an old sighting is no promise


def test_empty_looks_in_a_row_wait_longer_up_to_two_days():
    m = c.Camps()
    a, t, waits = camp(m), 0.0, []
    for _ in range(6):
        m.empty(a, t)
        waits.append(a.next_review - t)
        t = a.next_review
    assert waits == [6 * H, 12 * H, 24 * H, 48 * H, 48 * H, 48 * H]
    assert (a.looks_again, a.found_again) == (5, 0)
    m.saw(a, t, [20, 20])
    m.empty(a, t + 60)
    assert a.next_review == t + 60 + 6 * H  # somebody was there: from the start again


def test_only_two_looks_that_agree_are_a_sighting():
    m = c.Camps(max_level=35)
    a = camp(m)
    for levels in ([], [31], [31, 32], [None, 31], [31, 31, 13]):
        assert not m.saw(a, 5, levels) and a.state(5) == c.UNKNOWN
    assert m.saw(a, 5, [82, 31, 31]) and not a.danger  # one wrong reading
    m.saw(a, 6, [36, 36])
    assert a.state(6) == c.DANGEROUS and "36" in m.why_not(a, 6)


def test_what_cost_too_much_stays_dangerous_until_a_person_says_so():
    m = c.Camps()
    for k, more in enumerate(({"health_lost": 0.4}, {"fell": True})):
        a = camp(m, str(k))
        m.saw(a, 0, [31, 31])
        m.visit(a, 0, 4, 60, back=True, **more)
        m.saw(a, 10, [20, 20])
        assert a.state(10) == c.DANGEROUS and a.state(1000 * H) == c.DANGEROUS
    with pytest.raises(ValueError):
        m.trust("0", "")
    m.trust("0", "owner")
    assert m.camps["0"].state(10) == c.AVAILABLE


def test_three_ways_in_vain_and_an_arrival_counts_again():
    m = c.Camps()
    a = camp(m)
    m.saw(a, 0, [31, 31])
    m.not_reached(a, 1)
    m.not_reached(a, 2)
    assert a.state(3) == c.AVAILABLE
    m.not_reached(a, 3)
    assert a.state(3) == c.UNREACHABLE and m.next(3)["camp"] is None
    m.visit(a, 4, 1, 60)
    assert a.state(5) == c.AVAILABLE


@pytest.mark.parametrize("missing", ["waypoint_ok", "way_back_ok", "route"])
def test_safety_and_the_way_come_before_any_score(missing):
    m = c.Camps()
    a = camp(m, **{missing: [] if missing == "route" else False})
    m.saw(a, 0, [31, 31], 9)
    r = m.next(1)
    assert r["camp"] is None and "a" in r["not_now"] and r["ranking"] == []


@pytest.mark.parametrize("name", ["Dadaupa Gorge", "Stormterror's Lair", "Thousand Winds Temple", "Nowhere"])  # fmt: skip
def test_places_that_are_not_quiet_are_never_chosen(name):
    m = c.Camps()
    m.saw(camp(m, "x", name, ""), 0, [20, 20], 9)
    assert m.next(1) == {"camp": None, "why": "no place she may go to: x: not on the quiet list", "ranking": [], "not_now": {"x": "not on the quiet list"}, "look_again_at": None}  # fmt: skip


def test_the_better_place_wins_and_the_owners_order_breaks_a_tie():
    m = c.Camps()
    for id, region in (("w", "Windrise"), ("d", "Dawn Winery"), ("s", "Springvale")):
        m.saw(camp(m, id, region, ""), 0, [31, 31])
    assert [i for _, i in m.next(1)["ranking"]] == ["d", "s", "w"]
    m.visit(m.camps["w"], 1, 4, 60, encounters=4, back=True)
    m.visit(m.camps["s"], 1, 4, 60, encounters=1, back=True)
    m.visit(m.camps["d"], 1, 4, 60, encounters=1, back=True, climbs=6, falls=1, helped=1)  # fmt: skip
    assert [i for _, i in m.next(2)["ranking"]] == ["w", "s", "d"]


def test_upper_and_lower_springvale_stay_two_and_doubt_is_no_answer():
    m = c.Camps()
    up = m.add("up", "Springvale", "upper", area=3, pos=(0, 0), sigma=4)
    m.add("low", "Springvale", "lower", area=3, pos=(1, 0), sigma=4)
    assert m.find("Springvale", "upper", 3, (3, 0), 4) is up
    assert m.find("Springvale", "upper", 4, (3, 0), 4) is None  # another area
    assert m.find("Springvale", "upper", 3, (40, 0), 4) is None
    m.add("up2", "Springvale", "upper", area=3, pos=(8, 0), sigma=4)
    assert m.find("Springvale", "upper", 3, (4, 0), 4) is None  # both could be meant
    with pytest.raises(ValueError):
        m.add("up", "Springvale", "lower")
    m.add("up", "Springvale", "upper", area=3, pos=(4, 0), sigma=4)
    assert up.pos == [2, 0] and 2 <= up.sigma < 4


def test_the_file_comes_back_as_it_was_and_a_broken_one_is_not_overwritten(tmp_path):
    f = tmp_path / "camps.json"
    m = c.Camps(f)
    a = camp(m, pos=(1, 2), area=1)
    m.saw(a, 5, [31, 31], 2, "hilichurl")
    m.visit(a, 9, 4, 60, 2, 0.1, back=True)
    m.save()
    assert c.Camps(f).camps == m.camps and not f.with_suffix(".new").exists()
    for bad in ("{", json.dumps({"version": 99, "camps": []})):
        f.write_text(bad)
        with pytest.raises(ValueError):
            c.Camps(f)
        assert f.read_text() == bad


def test_saved_events_are_all_taken_or_none(tmp_path, capsys):
    rows = [
        {"at": 1, "do": "add", "camp": "a", "region": "Springvale", "pin": "upper", **READY},
        {"at": 2, "do": "saw", "camp": "a", "levels": [31, 31], "count": 1},
        {"at": 9, "do": "visit", "camp": "a", "minutes": 4, "travel_s": 60, "back": True},
    ]  # fmt: skip
    for bad in ({"at": 1, "do": "empty", "camp": "a"}, {"at": 10, "do": "trust", "camp": "a"}, {"at": 10, "do": "empty", "camp": "b"}):  # fmt: skip
        m = c.Camps()
        with pytest.raises(ValueError):
            c.replay(m, rows + [bad])
        assert m.camps == {}
    f, e = tmp_path / "camps.json", tmp_path / "events.jsonl"
    e.write_text("\n".join(map(json.dumps, rows)))
    assert c.main([str(f), "replay", str(e)]) == 0
    assert c.main([str(f), "next", "--now", "10"]) == 0
    said = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert said["camp"] == "a" and "Springvale (upper)" not in said["a_person_must_check"]  # fmt: skip
    assert said["a_person_must_check"][0] == "Dawn Winery (statue)"
    assert c.main([str(tmp_path / "none.json"), "next"]) == 1


def test_the_made_up_week_is_the_same_every_time_and_the_memory_helps():
    import camps_week as w

    assert w.week(3, True) == w.week(3, True)
    r = w.compare(1, 9)
    assert r["memory"]["empty"] < r["in_turn"]["empty"] / 2
