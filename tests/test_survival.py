"""Survival mode: a fight needs every check, an escape needs one alarm, and an unsteady reading is not a hit."""

import json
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


@pytest.mark.parametrize("gap", [{"enemies": []}, {"walking": False}])
def test_interrupted_sightings_do_not_count_towards_a_fight(gap):
    m = sv.Survival(sv.Limits(**ON))
    assert run(m, n=2) == sv.LOOK
    assert m.decide(seen(0.4, **gap)) == sv.LOOK
    assert run(m, n=2, t=0.6) == sv.LOOK
    assert m.decide(seen(1.0)) == sv.FIGHT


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


# -- the link to the game picture ------------------------------------------------------------------------------------
np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
import live  # noqa: E402


def picture(*bars):
    im = np.full((720, 1280, 3), (90, 140, 60), np.uint8)
    for x, wide in bars:
        cv2.rectangle(im, (x, 251), (x + wide - 1, 255), (80, 90, 255), -1)
    return im


class Game:
    def __init__(self, tmp_path, health=1.0, normal=1.0, water=(), **kw):
        self.hp, self.ok, self.sent, self.t = health, normal, [], 0.0
        self.live = live.Live(tmp_path, lambda crop, w: (0.0, 1.0 if w in water else 0.0), lambda f: self.hp, lambda f: self.ok,
                              memory=tmp_path / "costs.json", **kw)  # fmt: skip

    def send(self, act, **kw):
        self.sent.append((act, kw))
        return {"ok": True}

    def go(self, im, n=10):
        for _ in range(n):
            self.t += 0.35
            mode, s = self.live.judge(im, None, self.t, 0)
            if self.live.fighting:
                self.live.act(
                    mode,
                    s,
                    0,
                    self.send,
                    lambda s: None,
                    lambda way, cam: str(way),
                    lambda way: None,
                )
        return mode

    def clicks(self):
        return sum(a == "click" for a, _ in self.sent)


def test_fighting_needs_reviewed_encounters_even_after_the_bar_check(
    tmp_path, monkeypatch
):
    review = tmp_path / "meeting_reviews.jsonl"
    monkeypatch.setattr(live, "REVIEWS", review)
    monkeypatch.setattr(live, "bars_checked", lambda: True)

    def watching():
        game = Game(tmp_path, fight=True)
        game.go(picture((700, 50)))
        return not game.live.fighting and not game.sent

    # Missing, too few, repeated, malformed, unreviewed and risky decisions all block.
    assert watching()
    row = {
        "meeting": "fake/49",
        "only_watching": True,
        "enemy": "single_small",
        "would_fight": True,
    }
    first = "".join(
        json.dumps(dict(row, meeting=f"fake/{i}")) + "\n" for i in range(49)
    )
    for extra in (
        "",
        "{",
        json.dumps(dict(row, meeting="fake/1")),
        json.dumps(dict(row, only_watching=False)),
        json.dumps(dict(row, enemy="unknown")),
        json.dumps(dict(row, would_fight=0)),
        json.dumps(dict(row, enemy="strong_or_group")),
    ):
        review.write_text(first + extra)
        assert watching()
    review.write_text(
        first + json.dumps(dict(row, enemy="strong_or_group", would_fight=False))
    )
    assert not watching()
    assert not Game(tmp_path, fight=False).live.fighting
    shy = [json.dumps(dict(row, meeting=str(i), would_fight=i < 9)) for i in range(60)]
    review.write_text("\n".join(shy))
    assert watching()  # nine proposed fights prove too little
    review.write_text(first + json.dumps(row))
    monkeypatch.setattr(live, "bars_checked", lambda: False)
    assert watching()


@pytest.fixture
def reviewed(monkeypatch):
    """Simulate a passed review without looking for any private files."""
    monkeypatch.setattr(live, "meetings_checked", lambda: True)


def test_one_small_bar_is_fought_and_two_or_a_wide_one_are_not(tmp_path, reviewed):
    for name, bars, mode in (
        ("a", [(700, 50)], sv.FIGHT),
        ("b", [(300, 50), (700, 50), (500, 50)], sv.AVOID),
        ("c", [(700, 80)], sv.AVOID),
        ("d", [(300, 50), (700, 50)], sv.AVOID),
    ):
        (tmp_path / name).mkdir()
        g = Game(tmp_path / name, fight=True, checked=True)
        g.live.mem.costs = [
            0.01
        ] * 5  # two enemies must still be refused after cheap fights
        assert g.go(picture(*bars)) == mode
        assert bool(g.clicks()) == (mode == sv.FIGHT)


def test_hidden_health_cancels_the_previous_clear_looks(tmp_path, reviewed):
    game = Game(tmp_path, fight=True, checked=True)
    enemy = picture((700, 50))
    assert game.go(enemy, 2) == sv.LOOK
    game.live.pause()
    assert game.go(enemy, 1) == sv.LOOK
    assert game.go(enemy, 2) == sv.FIGHT
    before = game.clicks()
    game.live.pause()
    game.ok = 0.1
    game.go(enemy, 1)
    assert game.clicks() == before


@pytest.mark.parametrize(
    "switch", [{"fight": False, "checked": True}, {"fight": True, "checked": False}]
)
def test_without_the_switch_or_the_passed_check_it_only_watches(
    tmp_path, switch, reviewed
):
    g = Game(tmp_path, **switch)
    g.go(picture((700, 50)))
    assert g.sent == [] and g.live.count["would_fight"] == 1
    assert "only_watching" in (tmp_path / "survival.jsonl").read_text()


def test_it_never_clicks_into_a_menu(tmp_path, reviewed):
    g = Game(tmp_path, fight=True, checked=True)
    g.go(picture((700, 50)))
    before, g.ok = g.clicks(), 0.1
    g.go(picture((700, 50)), 8)
    assert before > 0 and g.clicks() == before


def test_a_target_must_still_be_visible_and_small_on_the_click_frame(
    tmp_path, reviewed
):
    game = Game(tmp_path, fight=True, checked=True)
    assert game.go(picture((700, 50))) == sv.FIGHT
    before = game.clicks()
    game.go(picture(), 1)
    game.go(picture((700, 80)), 1)
    assert game.clicks() == before


def test_interrupted_approach_never_clicks(tmp_path, reviewed):
    game = Game(tmp_path, fight=True, checked=True)
    game.send = lambda act, **kw: (
        {"ok": True, "let_go": "water close by"}
        if act == "hold"
        else Game.send(game, act, **kw)
    )
    assert game.go(picture((615, 50)), 3) == sv.FIGHT
    assert game.clicks() == 0
    # and the run goes on, so that the next look can get away
    s = sv.Seen(0, 1.0, [sv.Enemy(0.0, 10.0, "small", 0.9)], True, True, [0, 90], False)
    guard = lambda way: None  # noqa: E731
    assert game.live.act(sv.FIGHT, s, 0, game.send, lambda _s: None, lambda *_: "w", guard) == ""  # fmt: skip


def test_it_never_runs_into_water(tmp_path, reviewed):
    g = Game(tmp_path, fight=True, checked=True, water=(180, 135))
    g.go(picture((700, 50)))
    g.hp = 0.4
    g.go(picture((700, 50)), 4)
    ways = [k["keys"] for a, k in g.sent if a == "hold"]
    assert ways and not {"180", "135"} & set(ways)


@pytest.mark.parametrize("second", [None, 0.25, 0.32, 0.7, 0.8])
def test_healer_rechecks_the_fresh_bar_before_switching(tmp_path, second):
    g = Game(tmp_path, health=0.4, healer=4)
    g.go(picture(), 1)
    assert g.live.may_heal(g.hp, g.t)
    g.hp = second
    g.live.heal(g.send, lambda s: None, lambda: picture(), g.t)
    assert not any(act == "key" for act, _ in g.sent)
    assert g.live.count["heals"] == 0


@pytest.mark.parametrize("menu", [True, False])
def test_healer_cancels_when_the_next_frame_shows_a_menu_or_enemy(tmp_path, menu):
    g = Game(tmp_path, health=0.4, healer=4)
    g.go(picture(), 1)
    assert g.live.may_heal(g.hp, g.t)
    g.ok = 0.1 if menu else 1.0
    fresh = picture() if menu else picture((700, 50))
    g.live.heal(g.send, lambda s: None, lambda: fresh, g.t)
    assert not any(act == "key" for act, _ in g.sent)
    assert not g.live.may_heal(0.4, g.t + 1)
    assert g.live.may_heal(0.4, g.t + 6)


def test_healing_only_in_peace_and_not_forever(tmp_path):
    g = Game(tmp_path, health=0.4, healer=4)
    g.t = 100.0
    g.go(picture((700, 50)), 1)
    assert not g.live.may_heal(0.4, g.t)
    g.go(picture(), 20)
    assert g.live.may_heal(0.4, g.t)
    for _ in range(2):  # it does not help: wrong slot
        g.live.heal(g.send, lambda s: None, lambda: picture(), g.t)
        g.t += 30
    assert [k["name"] for a, k in g.sent if a == "key"] == ["4", "e", "q", "1"] * 2
    assert g.live.healer is None


@pytest.mark.parametrize("sign", ["bar", "loss", "one bad reading"])
def test_healing_stops_when_something_attacks(tmp_path, sign):
    """The owner, 2026-12-27: do not stand there frozen while they are attacking you. Healing took up to 7 seconds without a look."""
    g = Game(tmp_path, health=0.4, healer=4)
    g.t = 100.0
    g.go(picture(), 20)
    looks = [0]

    def now():
        looks[0] += 1
        if sign == "loss" and looks[0] >= 4:
            g.hp = 0.3
        if sign == "one bad reading":
            g.hp = 0.3 if looks[0] == 4 else 0.4
        return picture((700, 50)) if sign == "bar" and looks[0] >= 4 else picture()

    done = g.live.heal(g.send, lambda s: None, now, g.t)
    keys = [k["name"] for a, k in g.sent if a == "key"]
    if sign == "one bad reading":
        assert keys == ["4", "e", "q", "1"]
        return
    assert (
        done is None and keys == ["4", "1", "1"] and looks[0] <= 6
    )  # back within half a second
    assert g.live.count["heals"] == 0 and g.live.count["heals_stopped"] == 1
    assert not g.live.may_heal(0.4, g.t + 4) and g.live.healer == 4
    g.hp = 0.4
    g.t += 9
    g.go(picture(), 3)
    assert g.live.may_heal(0.4, g.t)  # calm again: it may try again


def test_the_check_of_the_bar_finder_wants_enough_pictures(tmp_path):
    import healthbar

    for name, im, n in (
        ("yes", picture((700, 50)), 50),
        ("no", picture(), 50),
        ("few", picture(), 9),
    ):
        (tmp_path / name).mkdir()
        for i in range(n):
            cv2.imwrite(str(tmp_path / name / f"{i}.png"), im)
    out = tmp_path / "checked.json"
    assert (
        healthbar.main(
            [
                "check",
                "--with-bar",
                str(tmp_path / "yes"),
                "--without",
                str(tmp_path / "few"),
                "--out",
                str(out),
            ]
        )
        == 1
    )
    assert (
        live.bars_checked(out) is False
        and live.bars_checked(tmp_path / "none.json") is False
    )
    assert (
        healthbar.main(
            [
                "check",
                "--with-bar",
                str(tmp_path / "yes"),
                "--without",
                str(tmp_path / "no"),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    assert live.bars_checked(out) is True


def test_pictures_are_sorted_by_the_numbers_a_person_wrote_down(tmp_path):
    import healthbar

    src = tmp_path / "run1" / "pictures"
    src.mkdir(parents=True)
    for i in range(14):
        cv2.imwrite(
            str(src / f"{i:05d}.png"), picture((700, 50)) if i in (2, 3) else picture()
        )
    assert len(healthbar.sheet(src)) == 2
    assert healthbar.sort(src, "3-4", "1", tmp_path / "out") == {"bar": 2, "no-bar": 11}
    with pytest.raises(SystemExit):
        healthbar.sort(src, "15", "", tmp_path / "out")


def test_it_turns_to_the_enemy_and_steps_closer_but_not_into_water(tmp_path, reviewed):
    def acts(name, x, **kw):
        (tmp_path / name).mkdir()
        g = Game(tmp_path / name, fight=True, checked=True, **kw)
        assert g.go(picture((x, 50))) == sv.FIGHT
        return g.sent

    right = acts("right", 940)
    turns = [kw["dx"] for a, kw in right if a == "mouse"]
    assert turns and all(210 < dx < 260 for dx in turns)  # 20 degrees
    assert ("hold", "w") in [(a, kw.get("keys")) for a, kw in right]
    ahead = acts("ahead", 615)
    assert "mouse" not in [a for a, _ in ahead] and "hold" in [a for a, _ in ahead]
    assert "hold" not in [a for a, _ in acts("water", 615, water=(0,))]


def test_an_enemy_out_of_reach_is_left_alone_and_teaches_nothing(tmp_path, reviewed):
    g = Game(tmp_path, fight=True, checked=True)
    im = picture((615, 50))
    assert g.go(im, 20) == sv.FIGHT
    assert g.go(im, 20) == sv.AVOID  # more than 10 seconds, nothing lost, nobody beaten
    assert (
        g.live.mem.costs == []
        and g.live.count["no contact"] == 1
        and g.live.count["won"] == 0
    )
    assert g.go(im, 60) == sv.AVOID  # not again at once
    assert g.go(im, 80) == sv.FIGHT  # after a while it may try again


def test_hurt_but_not_in_danger_heals_once_a_minute(tmp_path):
    """First night, 2026-12-28: whole runs with 54 to 60 % health and never a heal."""
    g = Game(tmp_path, health=0.6, healer=4)
    g.go(picture(), 1)
    assert g.live.may_heal(0.6, g.t) and not g.live.may_heal(0.75, g.t)
    g.live.last_heal = g.t - 30
    assert not g.live.may_heal(0.6, g.t) and g.live.may_heal(0.4, g.t)
    g.live.last_heal = g.t - 61
    assert g.live.may_heal(0.6, g.t)


def test_a_fallen_healer_means_not_one_more_key(tmp_path):
    """First night, 2026-12-28: pressing 4 for a fallen healer opened "Use revival item"; E, Q and 1 must not go in there."""
    g = Game(tmp_path, health=0.4, healer=4)
    g.go(picture(), 1)

    def send(what, **k):
        g.sent.append((what, k))
        if what == "key":
            g.hp = None
        return {"ok": True}

    assert g.live.heal(send, lambda s: None, lambda: picture(), g.t) is None
    assert [k["name"] for act, k in g.sent if act == "key"] == ["4"]
    assert g.live.healer is None and g.live.count["heals"] == 0


def test_the_owner_can_decide_to_fight_before_the_checks_pass(tmp_path, monkeypatch):
    import json

    import live

    monkeypatch.setattr(live, "meetings_checked", lambda: False)
    monkeypatch.setattr(live, "OWNER_OK", tmp_path / "owner_fight_ok.json")
    args = (tmp_path, lambda c, w: (0, 0), lambda f: 1.0, lambda f: 1.0)
    assert not live.Live(
        *args, fight=True, checked=False
    ).fighting  # no checks, no decision: watching only
    live.OWNER_OK.write_text(
        json.dumps({"by": "owner", "words": "test on real", "date": "2026-12-28"})
    )
    g = live.Live(*args, fight=True, checked=False)
    assert g.fighting and g.owner_decided
    assert not live.Live(
        *args, fight=False, checked=False
    ).fighting  # the switch itself is still needed
    live.OWNER_OK.write_text(
        json.dumps({"by": "someone", "words": "x", "date": "2026-12-28"})
    )
    assert not live.Live(*args, fight=True, checked=False).fighting


@pytest.mark.parametrize("fighting", [True, False])
def test_heals_up_to_fight_and_leaves_no_gap(tmp_path, monkeypatch, fighting):
    """Live, 2026-12-28: at 0.76 she was too weak to fight and too well to heal, in five runs."""
    monkeypatch.setattr(live, "owner_ok", lambda: fighting)
    monkeypatch.setattr(live, "bars_checked", lambda: False)
    g = Game(tmp_path, health=0.76, healer=4, fight=fighting)
    g.t = 100.0
    g.go(picture(), 1)
    assert g.live.fighting is fighting
    assert g.live.may_heal(0.76, g.t) is fighting
    if fighting:  # every health is good enough to fight, or low enough to heal
        assert g.live.heal_below > g.live.limits.start_health


def test_the_read_level_decides_small_or_strong(tmp_path, monkeypatch):
    import types

    import numpy as np

    import live

    monkeypatch.setattr(
        live.healthbar, "find", lambda full: [(0.45, 0.3, 0.6, 0.31)]
    )  # a long bar: near
    reader = types.SimpleNamespace(
        look=lambda now, full, bars: None, level=lambda now, since: 5
    )
    args = (tmp_path, lambda c, w: (0.0, 0.0), lambda f: 1.0, lambda f: 1.0)
    pic = np.zeros((720, 1280, 3), np.uint8)
    assert (
        live.Live(*args).seen(pic, pic[:192, :192], 1.0, 0).enemies[0].kind == "unknown"
    )  # by its length alone
    g = live.Live(*args, reader=reader, mine=40)
    e = g.seen(pic, pic[:192, :192], 1.0, 0).enemies[0]
    assert e.kind == "small" and e.sure >= 0.8  # level 5 against 40
    reader.level = lambda now, since: 38
    assert g.seen(pic, pic[:192, :192], 2.0, 0).enemies[0].kind == "strong"


@pytest.fixture(autouse=True)
def _no_owner_decision(tmp_path, monkeypatch):
    """The PC's own owner_fight_ok.json must not change these tests; the owner test writes its own."""
    import live

    monkeypatch.setattr(live, "OWNER_OK", tmp_path / "owner_fight_ok.json")


def test_a_level_read_at_an_earlier_meeting_does_not_count(tmp_path, monkeypatch):
    """The weak one read ten seconds ago must not make the next, strong one look weak; and the run's own time and the
    reader's clock differ (found in review, 2026-12-28: readings never went old)."""
    import levels
    import numpy as np

    bars = [(0.45, 0.3, 0.6, 0.31)]
    monkeypatch.setattr(live.healthbar, "find", lambda full: bars)
    reader = levels.Reader(command=None)
    reader.p, reader.look = None, lambda now, full, found: None
    pic, start = np.zeros((720, 1280, 3), np.uint8), 5000.0
    args = (tmp_path, lambda c, w: (0.0, 0.0), lambda f: 1.0, lambda f: 1.0)
    g = live.Live(*args, reader=reader, mine=40, t0=start)

    def kind(t):
        return g.seen(pic, pic[:192, :192], t, 0).enemies[0].kind

    assert kind(1.0) == "unknown"
    reader.read = [(start + 1.2, 5), (start + 1.6, 5)]
    assert kind(1.9) == "small"
    bars.clear()
    g.seen(pic, pic[:192, :192], 4.0, 0)
    bars.append((0.45, 0.3, 0.6, 0.31))
    assert kind(5.0) == "unknown"  # somebody new
    for t in (5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5):
        kind(t)
    reader.read = [(start + 5.1, 5), (start + 5.2, 5)]
    assert kind(9.0) == "small"
    for t in (9.5, 10.0, 10.5, 11.0, 11.5):
        kind(t)
    assert kind(12.0) == "unknown"  # still in sight, but read too long ago


def test_a_fight_she_left_stops_fights_for_this_run_not_for_ever(tmp_path):
    import survival as sv

    f = tmp_path / "costs.json"
    m = sv.Memory(f)
    m.add(0.05, 1, won=False)
    assert m.cost() == 0.5  # this run: no more fights
    assert sv.Memory(f).cost() == 0.25  # the next run: the careful first guess again
    m.add(0.6, 1, won=False)
    assert sv.Memory(f).cost() == 0.6  # what a fight really cost is kept


def test_modes_change_the_way_of_playing_never_the_safety(tmp_path, monkeypatch):
    import types

    sys.path.append(str(Path(live.__file__).parents[1] / "outdoor_map"))
    import modes

    args = (tmp_path, lambda c, w: (0.0, 0.0), lambda f: 1.0, lambda f: 1.0)
    plain = live.Live(*args)
    for name in modes.MODES:
        a = types.SimpleNamespace(fight=False, room=2, items=False)
        g = live.Live(*args, fight=a.fight, **modes.apply(a, name))
        assert not a.fight and not g.fighting  # a mode never switches fighting on
        for key in modes.KEEP:
            assert getattr(g.limits, key) == getattr(plain.limits, key), (name, key)
    a = types.SimpleNamespace(fight=False, room=2, items=False)
    assert modes.apply(a, None) == {} and a.room == 2 and not a.items
    assert modes.apply(a, "berserker")["weaker_by"] == 5 and a.room == 0
