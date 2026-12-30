"""Teleport through the big map: picking a waypoint, the area memory, and the checked steps (pretend game)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import teleport as t  # noqa: E402


def test_unlocked_pins_are_blue_and_locked_ones_grey():
    blue = np.zeros((28, 23, 3), np.uint8)
    blue[10:18, 8:15] = (230, 170, 40)  # BGR blue diamond
    grey = np.full((28, 23, 3), 120, np.uint8)
    assert t.unlocked(blue)
    assert not t.unlocked(grey)


def test_pick_lands_far_from_explored_places_and_stays_on_screen():
    pts = [(700.0, 360.0), (900.0, 600.0), (300.0, 600.0), (1100.0, 400.0)]
    # (700,360) is too close; (1100,400) lies under the panel; the west one is further from an earlier area in the east
    (x, y), land = t.pick(pts, [0.0, 0.0], [[0.0, 0.0], [300.0, 250.0]])
    assert (x, y) == (300.0, 600.0)
    assert np.allclose(land, [-340.0, 240.0])
    assert t.pick([(700.0, 360.0)], [0.0, 0.0], [[0.0, 0.0]]) is None


def test_areas_keep_their_own_memory(tmp_path):
    a = t.Areas(tmp_path / "area.json")
    assert a.memory(tmp_path / "main") == str(tmp_path / "main")
    a.moved([-340.0, 240.0])
    b = t.Areas(tmp_path / "area.json")
    assert b.area == 1 and b.memory(tmp_path / "main").endswith("main-area1")
    assert b.places[-1] == [-340.0, 240.0]


ICONS = dict.fromkeys(t.ICONS)


class _Game:
    """Pretend game: answers the steps, and shows what the checks expect."""

    def __init__(self, panel=True, comes_back=True, refuse=""):
        self.refuse = refuse
        self.sent, self.state, self.panel, self.comes_back = (
            [],
            "walk",
            panel,
            comes_back,
        )

    def send(self, action, **k):
        self.sent.append((action, k.get("name") or (k.get("x"), k.get("y"))))
        if action == "key" and k.get("name") == "m":
            self.state = "map"
        elif action == "click" and self.state == "map" and self.panel:
            self.state = "panel"
        elif action == "key" and k.get("name") == "f" and self.state == "panel":
            self.state = "walk" if self.comes_back else "loading"
        elif action == "key" and k.get("name") == "escape":
            # one level back each time; from the walking screen it opens the game's menu, like the real game
            self.state = {"panel": "map", "map": "walk", "walk": "menu"}.get(
                self.state, "walk"
            )
        return {"ok": self.refuse != action}

    def shot(self):
        return self.state


def _patch(monkeypatch):
    monkeypatch.setattr(t, "map_open", lambda img, icons: img in ("map", "panel"))
    monkeypatch.setattr(t, "panel_open", lambda img, icons: img == "panel")
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [(300.0, 600.0)])


def test_go_teleports_and_starts_a_new_area(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(), t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, ICONS, areas, lambda img: img == "walk", lambda s: None)
    assert r["ok"], r
    assert [s[0] for s in g.sent] == ["key", "click", "key"]
    assert areas.area == 1


def test_go_closes_the_map_when_the_panel_is_not_a_waypoint(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(panel=False), t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, ICONS, areas, lambda img: img == "walk", lambda s: None)
    assert not r["ok"] and "panel" in r["why"]
    assert g.sent[-1] == ("key", "escape") and areas.area == 0
    assert ("key", "f") not in g.sent  # never pressed F on something else


def test_go_reports_when_the_game_does_not_come_back(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(comes_back=False), t.Areas(tmp_path / "area.json")
    r = t.go(
        g.send,
        g.shot,
        ICONS,
        areas,
        lambda img: img == "walk",
        lambda s: None,
        wait_s=3,
    )
    assert not r["ok"] and areas.area == 0 and not r["walking"]


def test_the_map_is_closed_without_opening_the_menu(tmp_path, monkeypatch):
    """2026-12-27: Escape was always pressed twice; with only the map open, the second one opened the game's menu."""
    _patch(monkeypatch)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [])
    g = _Game()
    r = t.go(g.send, g.shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: img == "walk", lambda s: None)  # fmt: skip
    assert not r["ok"] and r["walking"] and g.state == "walk"
    assert g.sent.count(("key", "escape")) == 1


def test_nothing_is_pressed_without_the_map_icons(tmp_path):
    g = _Game()
    r = t.go(g.send, g.shot, {}, t.Areas(tmp_path / "a.json"), lambda img: img == "walk", lambda s: None)  # fmt: skip
    assert not r["ok"] and r["walking"] and g.sent == []


def test_a_refused_click_does_not_lead_to_a_key(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g = _Game(refuse="click")
    r = t.go(g.send, g.shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: img == "walk", lambda s: None)  # fmt: skip
    assert not r["ok"] and ("key", "f") not in g.sent and r["walking"]


def test_stuck_on_a_rock_escape_is_pressed_only_while_the_map_is_seen(tmp_path, monkeypatch):  # fmt: skip
    """There is no walking screen on a rock: Escape there would open the game's menu."""
    _patch(monkeypatch)
    g = _Game()
    g.state = "rock"
    monkeypatch.setattr(t, "map_open", lambda img, icons: False)
    r = t.go(g.send, g.shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: False, lambda s: None, stuck=True)  # fmt: skip
    assert not r["ok"] and ("key", "escape") not in g.sent
    g = _Game(panel=False)
    _patch(monkeypatch)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [])
    r = t.go(g.send, g.shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: False, lambda s: None, stuck=True)  # fmt: skip
    assert not r["ok"] and g.sent.count(("key", "escape")) == 1 and g.state == "walk"


def test_a_place_not_known_as_quiet_is_never_jumped_to(tmp_path, monkeypatch):
    """First night, 2026-12-28: a jump into Stormterror's Lair cost three characters."""
    _patch(monkeypatch)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [(300.0, 600.0), (420.0, 200.0), (800.0, 600.0)])  # fmt: skip
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    g, areas = _Game(), t.Areas(tmp_path / "a.json")
    r = t.go(g.send, g.shot, ICONS, areas, safe=lambda img: False, **walk)
    assert not r["ok"] and ("key", "f") not in g.sent and g.state == "walk", r
    assert len({k for act, k in g.sent if act == "click"}) == 3 and areas.area == 0
    answers = iter([False, True])
    g, areas = _Game(), t.Areas(tmp_path / "b.json")
    r = t.go(g.send, g.shot, ICONS, areas, safe=lambda img: next(answers), **walk)
    assert r["ok"] and [act for act, _ in g.sent].count("click") == 2
    assert g.sent.count(("key", "f")) == 1


def test_a_pin_that_opens_something_else_means_the_next_pin(tmp_path, monkeypatch):
    """Night run, 2026-12-28: the first pin opened no waypoint panel, and the run ended with the map still open."""
    _patch(monkeypatch)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [(300.0, 600.0), (300.0, 150.0)])  # fmt: skip
    g, clicks = _Game(), []
    monkeypatch.setattr(t, "map_open", lambda img, icons: img in ("map", "list", "panel"))  # fmt: skip
    real = g.send

    def send(action, **k):
        r = real(action, **k)
        if action == "click":
            clicks.append((k["x"], k["y"]))
            g.state = "list" if len(clicks) == 1 else "panel"
        elif k.get("name") == "escape" and len(clicks) == 1:
            g.state = "map"
        return r

    r = t.go(send, g.shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: img == "walk", lambda s: None)  # fmt: skip
    assert r["ok"] and len(set(clicks)) == 2 and g.sent.count(("key", "f")) == 1


def test_a_map_that_closes_slowly_gets_no_second_escape(tmp_path, monkeypatch):
    _patch(monkeypatch)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [])
    g, now = _Game(), [0.0]
    gone = []

    def shot():
        if g.state == "walk" and g.sent:
            gone.append(now[0]) if not gone else None
            return "closing" if now[0] - gone[0] < 2.5 else "walk"
        return g.state

    r = t.go(g.send, shot, ICONS, t.Areas(tmp_path / "a.json"), lambda img: img == "walk", lambda s: now.__setitem__(0, now[0] + s))  # fmt: skip
    assert r["walking"] and g.sent.count(("key", "escape")) == 1 and g.state == "walk"


def test_pictures_of_two_areas_never_share_a_place_name(tmp_path):
    import drive_explore as de

    mem = tmp_path / "main"
    assert de.area_name("night", None) == de.area_name("night", mem) == "night-area0"
    t.Areas(tmp_path / "area.json").moved([-340.0, 240.0])
    assert de.area_name("night", str(mem)) == "night-area1"


def test_a_refused_pin_is_not_looked_at_again(tmp_path, monkeypatch):
    """Night of 2026-12-28: the same three far pins were looked at each time, none was quiet, and she never moved on."""
    _patch(monkeypatch)
    pins = [(300.0, 600.0), (420.0, 160.0), (800.0, 600.0), (640.0, 640.0), (900.0, 200.0)]  # fmt: skip
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: pins)
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    clicked, path = [], tmp_path / "area.json"

    def one():
        g, areas = _Game(), t.Areas(path)  # a new run: the file remembers
        good = lambda img: clicked[-1] == (640.0, 640.0)  # noqa: E731

        def send(action, **k):
            if action == "click":
                clicked.append((k["x"], k["y"] + 2))
            return g.send(action, **k)

        return t.go(send, g.shot, ICONS, areas, safe=good, **walk)

    first, second = one(), one()
    assert not first["ok"] and second["ok"]
    assert len(clicked) == len(set(clicked)) <= 5
    assert t.Areas(path).area == 1 and len(t.Areas(path).refused) == len(clicked) - 1


def test_fleeing_goes_back_to_a_place_she_knows():
    """Night of 2026-12-28: no new quiet waypoint, so she stayed with the enemy. Back to one she has been to is good enough."""
    here, before = (
        [0.0, 0.0],
        [-340.0, 240.0],
    )  # the pin at (300, 600) is where she was before
    pts = [(300.0, 600.0), (800.0, 650.0), (650.0, 365.0)]
    assert t.pick(pts, here, [before, here])[0] == (800.0, 650.0)
    assert t.pick(pts, here, [before, here], known=True)[0] == (300.0, 600.0)
    assert t.pick(pts, here, [before, here], known=True, refused=[before])[0] == (800.0, 650.0)  # fmt: skip
    assert (
        t.pick(pts[2:], here, [before, here], known=True) is None
    )  # where she stands now


def test_back_at_a_known_waypoint_the_old_memory_is_used_again(tmp_path):
    p = tmp_path / "area.json"
    a = t.Areas(p)
    a.moved([-340.0, 240.0])
    a.moved([100.0, 200.0])
    a.moved([-336.0, 243.0])
    assert a.area == 1 and len(a.places) == 3
    b = t.Areas(p)
    assert b.area == 1 and b.memory("main") == "main-area1"
    b.moved([500.0, 0.0])
    assert b.area == 3 and t.Areas(p).numbers == [0, 1, 2, 3]
    # an old file whose places do not fit the area's number: never a wrong memory
    p.write_text('{"area": 7, "world": [9, 9], "places": [[0, 0], [300, 0], [9, 9]]}')
    c = t.Areas(p)
    c.moved([300.0, 0.0])
    assert c.area == 8


def test_among_rocks_a_known_place_is_better_than_staying(tmp_path, monkeypatch):
    _patch(monkeypatch)
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    for stuck in (True, False):
        a = t.Areas(tmp_path / f"{stuck}.json")
        a.moved([-340.0, 240.0])
        a.moved([0.0, 0.0])  # the only pin, (300, 600), is where she was before
        a.done = [1]  # nothing new is left there: only worth it to get out of the rocks
        r = t.go(_g := _Game().send, _g.__self__.shot, ICONS, a, stuck=stuck, **walk)
        assert r["ok"] == stuck and a.area == (1 if stuck else 2)


def test_among_rocks_the_last_try_goes_to_a_known_place(tmp_path, monkeypatch):
    _patch(monkeypatch)
    pins = [(300.0, 600.0), (420.0, 160.0), (800.0, 600.0), (900.0, 200.0), (640.0, 160.0)]  # fmt: skip
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: pins)
    a, g, clicked = t.Areas(tmp_path / "a.json"), _Game(), []
    a.moved([-340.0, 240.0])
    a.moved([0.0, 0.0])

    def send(action, **k):
        if action == "click":
            clicked.append((k["x"], k["y"] + 2))
        return g.send(action, **k)

    r = t.go(send, g.shot, ICONS, a, lambda img: img == "walk", lambda s: None, stuck=True, safe=lambda img: clicked[-1] == (300.0, 600.0))  # fmt: skip
    assert r["ok"] and len(clicked) == t.TRIES and a.area == 1


def test_waypoints_tell_how_far_she_has_walked(tmp_path):
    rng = np.random.default_rng(3)
    world = rng.uniform(-600, 600, (40, 2))

    def screen(at):
        p = world - at + t.PLAYER
        return [tuple(q) for q in p if 60 < q[0] < 1280 and 0 < q[1] < 720]

    a = t.Areas(tmp_path / "a.json")
    assert a.align(screen([0, 0])) == 0  # the first look: nothing to compare with
    for at in ([40.0, -25.0], [110.0, 30.0], [60.0, 90.0]):
        assert a.align(screen(at)[1:] + [(333.0, 333.0)]) >= 3
        assert np.hypot(*np.subtract(a.world, at)) < 1.0
    b = t.Areas(tmp_path / "a.json")
    b.world = [5000.0, 5000.0]  # nothing fits: never a guess
    assert b.align(screen([0, 0])) == 0 and b.world == [5000.0, 5000.0]


def test_a_used_up_area_means_back_to_a_known_one_with_new_ground(tmp_path, monkeypatch):  # fmt: skip
    """Night of 2026-12-28: no new quiet waypoint in reach, 2.1 new squares a minute, and she could not leave."""
    _patch(monkeypatch)
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    a = t.Areas(tmp_path / "a.json")
    a.moved([-340.0, 240.0])
    a.moved([0.0, 0.0])
    a.used_up()
    g = _Game()
    r = t.go(g.send, g.shot, ICONS, a, **walk)
    assert r["ok"] and a.area == 1
    # both used up: she stays
    b = t.Areas(tmp_path / "b.json")
    b.moved([-340.0, 240.0])
    b.used_up()
    b.moved([0.0, 0.0])
    b.used_up()
    g = _Game()
    assert not t.go(g.send, g.shot, ICONS, b, **walk)["ok"] and g.state == "walk"


def test_waypoints_refused_by_the_old_name_check_are_asked_again(tmp_path):
    p = tmp_path / "area.json"
    p.write_text(
        '{"area": 0, "world": [0, 0], "places": [[0, 0]], "refused": [[5, 5]]}'
    )
    a = t.Areas(p)
    assert a.refused == []
    a.refuse([100.0, 5.0])
    assert t.Areas(p).refused == a.refused != []


def test_nothing_new_in_reach_means_a_step_towards_a_far_waypoint(tmp_path):
    """Night of 2026-12-28: "no unlocked waypoint far enough (9 on screen)", so she stayed in a used-up area."""
    p = tmp_path / "a.json"
    a = t.Areas(p)
    a.moved([300.0, 0.0])
    a.moved([0.0, 0.0])
    a.done = [1, 2]
    a.pins = [[-300.0, 0.0], [-600.0, 0.0], [300.0, 0.0], [950.0, 0.0]]
    a.moved([-300.0, 0.0])
    a.moved([300.0, 0.0])
    a.moved([0.0, 0.0])
    # both known places can be clicked; from the right one the far waypoint is off the map
    screen = [(340.0, 360.0), (940.0, 360.0)]
    assert t.pick(screen, a.world, a.places) is None
    choice = a.step_towards_new(screen)
    assert choice[0] == (340.0, 360.0) and a.hopped == [[-600.0, 0.0]]
    a.moved(choice[1], on_the_way=True)
    b = t.Areas(p)
    assert b.on_the_way  # the next run jumps on at once
    b.moved([0.0, 0.0])
    assert not t.Areas(p).on_the_way
    # a way may take several jumps, so a far waypoint is the goal up to three times; then never again: no to and fro
    assert b.step_towards_new(screen) is not None
    assert b.step_towards_new(screen) is not None
    assert b.step_towards_new(screen) is None


def test_the_way_to_a_new_waypoint_may_take_several_jumps_and_lead_away_first(tmp_path):
    """She stands at C; the waypoint not seen yet can be clicked only from A: C -> B -> A -> new, and the first jump leads away from it."""
    a = t.Areas(tmp_path / "area.json")
    first, middle, here, new = [900.0, 0.0], [600.0, -200.0], [300.0, 0.0], [700.0, 300.0]  # fmt: skip
    a.places, a.numbers = [[0.0, 0.0], first, middle, here], [0, 1, 2, 3]
    a.area, a.world, a.pins, a.done = 3, here, [first, middle, here, new], [1, 2, 3]
    on_screen = [tuple(np.subtract(p, here) + t.PLAYER) for p in (middle, new)]
    on_screen = [p for p in on_screen if p[0] <= 1270 and 0 < p[1] < 720]
    pin, land = a.step_towards_new(on_screen)
    assert np.allclose(land, middle)
    a.moved(land, on_the_way=True)
    pin, land = a.step_towards_new([tuple(np.subtract(first, middle) + t.PLAYER)])
    assert np.allclose(land, first)


def test_a_waypoint_that_never_shows_is_given_up(tmp_path):
    a = t.Areas(tmp_path / "area.json")
    a.places, a.numbers, a.area = [[0.0, 0.0], [280.0, 0.0], [0.0, 300.0]], [0, 1, 2], 2
    a.world, a.pins = [0.0, 300.0], [[280.0, 0.0], [0.0, 300.0], [560.0, 0.0]]
    pts = [tuple(np.subtract([280.0, 0.0], a.world) + t.PLAYER)]
    got = [a.step_towards_new(pts) for _ in range(5)]
    assert [g is not None for g in got] == [True, True, True, False, False]


class _Ends(_Game):
    """Teleport is pressed, and then: "panel" or "map" stays, or it loads for ``load`` looks. ``slow``: looks a closing map stays seen."""

    def __init__(self, after, load=0, slow=0, closes=True):
        super().__init__()
        self.after, self.load, self.slow, self.closes, self.closing = after, load, slow, closes, 0  # fmt: skip

    def send(self, action, **k):
        self.sent.append((action, k.get("name") or "click"))
        name = k.get("name")
        if name == "m":
            self.state = "map"
        elif action == "click":
            self.state = "panel"
        elif name == "f":
            self.state = self.after
        elif name == "escape":
            if self.closing:
                self.state = "menu"  # pressed while the map was still closing
            elif self.state == "panel" and self.closes:
                self.state = "map"
            elif self.state == "map":
                self.closing = self.slow + 1
            elif self.state in ("walk", "loading"):
                self.state = "menu"
        return {"ok": True}

    def shot(self):
        if self.closing:
            self.closing -= 1
            if not self.closing:
                self.state = "walk"
        if self.state == "loading":
            self.load -= 1
            if self.load < 0:
                self.state = "walk"
        return self.state


def _end(tmp_path, monkeypatch, g):
    _patch(monkeypatch)
    slept, areas = [], t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, ICONS, areas, lambda img: img == "walk", slept.append)
    after = g.sent[g.sent.index(("key", "f")) + 1 :]
    assert g.state != "menu"
    return r, areas, after, sum(slept)


def test_a_slow_loading_screen_gets_more_time_and_no_key(tmp_path, monkeypatch):
    r, areas, after, _ = _end(tmp_path, monkeypatch, _Ends("loading", load=50))
    assert r["ok"] and areas.area == 1 and after == []


def test_loading_for_ever_ends_the_run_without_a_key(tmp_path, monkeypatch):
    r, areas, after, s = _end(tmp_path, monkeypatch, _Ends("loading", load=10**6))
    assert not r["ok"] and not r["walking"] and areas.area == 0 and after == []
    assert 60 <= s < 90 and "nothing was pressed" in r["why"]


def test_teleport_not_taken_the_panel_and_then_the_map_are_closed(tmp_path, monkeypatch):  # fmt: skip
    for slow in (0, 7):  # the map may close slowly
        r, areas, after, s = _end(tmp_path, monkeypatch, _Ends("panel", slow=slow))
        assert not r["ok"] and r["walking"] and "panel stayed" in r["why"]
        assert after == [("key", "escape")] * 2 and areas.area == 0 and s < 30
        r, areas, after, _ = _end(tmp_path, monkeypatch, _Ends("map", slow=slow))
        assert not r["ok"] and r["walking"] and "map stayed" in r["why"]
        assert after == [("key", "escape")]


def test_what_cannot_be_closed_ends_the_run_after_two_keys(tmp_path, monkeypatch):
    g = _Ends("panel", closes=False)
    r, areas, after, _ = _end(tmp_path, monkeypatch, g)
    assert not r["ok"] and not r["walking"] and areas.area == 0
    assert 1 <= len(after) <= 2


def test_a_map_seen_for_a_moment_while_it_loads_is_left_alone(tmp_path, monkeypatch):
    g = _Ends("loading", load=20)
    real, n = g.shot, []

    def shot():
        now = real()
        n.append(now)
        # three looks that still show the map, as it fades out
        return "map" if now == "loading" and n.count("loading") <= 3 else now

    g.shot = shot
    r, _, after, _ = _end(tmp_path, monkeypatch, g)
    assert r["ok"] and after == []


def test_one_escape_that_closes_both_is_not_followed_by_another(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, clock = _Ends("panel"), [0.0, None]

    def sleep(s):
        clock[0] += s
        if clock[1] is not None and clock[0] - clock[1] > 2.0:
            g.state = "walk"  # the map has faded

    def send(action, **k):
        g.sent.append((action, k.get("name") or "click"))
        name = k.get("name")
        if name == "escape":
            g.state = "menu" if clock[1] is not None else "map"
            clock[1] = clock[0]
        elif action == "click":
            g.state = "panel"
        elif name == "m":
            g.state = "map"
        return {"ok": True}

    r = t.go(send, lambda: g.state, ICONS, t.Areas(tmp_path / "a.json"), lambda i: i == "walk", sleep)  # fmt: skip
    assert not r["ok"] and r["walking"] and g.sent.count(("key", "escape")) == 1


def test_among_rocks_a_used_up_place_comes_last(tmp_path, monkeypatch):
    """Night of 2026-12-28, 04:00: out of the rocks straight into the used-up area 10, and then 5 minutes with nothing new."""
    _patch(monkeypatch)
    pins = [(740.0, 360.0), (340.0, 360.0)]  # used up and near; still open and further away  # fmt: skip
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: pins)
    for done, want in (([1], 2), ([1, 2], 1)):
        a, g = t.Areas(tmp_path / f"a{want}.json"), _Game()
        a.moved([100.0, 0.0])
        a.moved([-300.0, 0.0])
        a.moved([0.0, 0.0])
        a.done = done
        r = t.go(g.send, g.shot, ICONS, a, lambda img: img == "walk", lambda s: None, stuck=True)  # fmt: skip
        assert r["ok"] and r["area"] == want


def test_a_region_alone_will_do_only_beside_a_quiet_place(tmp_path, monkeypatch):
    """Night of 2026-12-28: most panels near her say only "Starfell Valley"; at its far end that is Cape Oath."""
    _patch(monkeypatch)
    beside, far = (760.0, 360.0), (340.0, 360.0)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [far, beside])
    p = tmp_path / "a.json"
    a, g = t.Areas(p), _Game()
    a.moved([0.0, 0.0])
    a.quiet = [[0.0, 0.0]]
    r = t.go(g.send, g.shot, ICONS, a, lambda img: img == "walk", lambda s: None, safe=lambda img: "near")  # fmt: skip
    assert r["ok"] and r["pin"] == [760, 360]
    b = t.Areas(p)
    # she landed on a region's name: that is no quiet place to go on from
    assert b.quiet == [[0.0, 0.0]] and b.later == [[-300.0, 0.0]] and not b.refused
    # a quiet place beside it later: then it may be asked again
    assert b.no() == [[-300.0, 0.0]]
    b.quiet.append([-200.0, 0.0])
    assert b.no() == []


def test_when_everything_is_used_up_the_best_known_area_gets_another_look(
    tmp_path, monkeypatch
):
    """Night of 2026-12-28, 04:01 to 04:26: no way to anything new, and she stayed where there was nothing left."""
    _patch(monkeypatch)
    pins = [(740.0, 360.0), (340.0, 360.0), (640.0, 560.0)]
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: pins)
    a, g = t.Areas(tmp_path / "a.json"), _Game()
    for q in ([100.0, 0.0], [-300.0, 0.0], [0.0, 200.0], [0.0, 0.0]):
        a.moved(q)
    a.done, a.yields = [1, 2, 3, 4], {1: 0.4, 2: 3.8, 3: 2.0, 4: 0.0}
    r = t.go(g.send, g.shot, ICONS, a, lambda img: img == "walk", lambda s: None)
    assert r["ok"] and r["area"] == 2
    b = t.Areas(tmp_path / "a.json")
    assert (
        2 not in b.done and not b.on_the_way
    )  # so the next run walks there and does not jump on at once
    assert b.yields[2] == 3.8


def test_a_waypoint_on_the_right_of_the_map_can_be_clicked():
    """Night of 2026-12-28, 04:34: the PC clicked (968, 362) by hand and landed; the program had left that side out for five runs."""
    assert t.pick([(968.0, 362.0)], [0.0, 0.0], [[0.0, 0.0]])[0] == (968.0, 362.0)
    for edge in ((1240.0, 40.0), (1250.0, 360.0), (640.0, 700.0), (30.0, 360.0)):
        assert t.pick([edge], [0.0, 0.0], [[0.0, 0.0]]) is None


def test_a_place_noted_beside_its_waypoint_is_put_onto_it(tmp_path):
    a = t.Areas(tmp_path / "a.json")
    a.pins = [[300.0, 0.0], [0.0, 200.0], [-250.0, -100.0], [500.0, 300.0]]
    a.moved([335.0, 18.0])  # by hand, after a walk of 39 px
    a.moved([100.0, 100.0])  # a statue: no waypoint near
    a.quiet = [[335.0, 18.0]]
    a.world = [20.0, -10.0]
    points = [tuple(np.subtract(q, [0.0, 0.0]) + t.PLAYER) for q in a.pins]
    assert a.align(points) == 4 and np.allclose(a.world, [0.0, 0.0])
    assert a.places == [[0.0, 0.0], [300.0, 0.0], [100.0, 100.0]]
    assert a.quiet == [[300.0, 0.0]] and a.numbers == [0, 1, 2]


def test_a_pin_that_is_not_there_is_forgotten_after_three_looks(tmp_path):
    a = t.Areas(tmp_path / "a.json")
    real = [[300.0, 0.0], [0.0, 200.0], [-250.0, -100.0], [100.0, -220.0]]
    a.pins = real + [[-200.0, 150.0], [900.0, 0.0]]  # one ghost, one off the screen
    points = [tuple(np.add(q, t.PLAYER)) for q in real]
    a.align(points)
    a.align(points)
    assert [-200.0, 150.0] in a.pins and t.Areas(a.path).missed
    a.align(points)
    assert a.pins == real + [[900.0, 0.0]] and not a.missed
    # once not found is nothing: seen again, the count starts anew
    a.align(points[1:])
    a.align(points)
    a.align(points[1:])
    a.align(points[1:])
    assert real[0] in a.pins


def test_fleeing_goes_to_a_known_place_that_is_not_used_up(tmp_path, monkeypatch):
    """Night of 2026-12-28, 05:09: away from an enemy to the closest known place, which was used up."""
    _patch(monkeypatch)
    pins = [(540.0, 360.0), (340.0, 360.0)]
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: pins)
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    for done, area in (([1], 2), ([1, 2], 1)):
        a = t.Areas(tmp_path / f"{len(done)}.json")
        a.moved([-100.0, 0.0])
        a.moved([-300.0, 0.0])
        a.moved([0.0, 0.0])
        a.done = done
        g = _Game()
        assert t.go(g.send, g.shot, ICONS, a, known=True, **walk)["ok"]
        assert a.area == area


class _WideGame(_Game):
    """A pretend game whose big map is larger than the screen and can be moved, a little less far than asked for."""

    def __init__(self, pins, can_drag=True, slip=0.93):
        super().__init__()
        self.pins, self.can_drag, self.slip = np.array(pins, float), can_drag, slip
        self.at = self.middle = np.zeros(2)
        self.chosen, self.drags = None, 0

    def send(self, action, **k):
        if action == "drag":
            self.drags += 1
            if self.can_drag and self.state == "map":
                self.middle = self.middle - self.slip * np.array([k["x2"] - k["x1"], k["y2"] - k["y1"]])  # fmt: skip
            return {"ok": self.can_drag}
        if action == "key" and k.get("name") == "m":
            self.middle = self.at
        if action == "click":
            self.chosen = self.middle + np.array([k["x"], k["y"] + 2]) - t.PLAYER
        r = super().send(action, **k)
        if action == "key" and k.get("name") == "f" and self.state == "walk":
            self.at = self.middle = self.chosen
        return r

    def on_screen(self):
        p = self.pins - self.middle + t.PLAYER
        return [tuple(q) for q in p if 0 < q[0] < 1280 and 0 < q[1] < 720]


def _wide(tmp_path, monkeypatch, **kw):
    _patch(monkeypatch)
    near = [[200.0, 100.0], [-150.0, -200.0], [420.0, -60.0], [300.0, 250.0], [-300.0, 150.0], [500.0, 180.0]]  # fmt: skip
    g = _WideGame(near + [[900.0, 50.0]], **kw)
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: g.on_screen())
    a = t.Areas(tmp_path / "area.json")
    a.refused = [
        list(q) for q in near
    ]  # like Springvale: every waypoint in reach is no quiet place
    walk = dict(walking=lambda img: img == "walk", sleep=lambda s: None)
    return g, a, lambda **k: t.go(g.send, g.shot, ICONS, a, **walk, **k)


def test_the_map_is_moved_to_find_a_waypoint_further_away(tmp_path, monkeypatch):
    g, a, go = _wide(tmp_path, monkeypatch)
    r = go()
    assert not r["ok"] and r["why"].startswith(t.NO_WAY) and g.drags == 0
    r = go(move_map=True)
    assert r["ok"] and g.drags >= 1 and np.allclose(g.at, [900.0, 50.0], atol=1)
    assert np.allclose(
        a.world, g.at, atol=6
    )  # and she knows where she is, though the map slid less far
    assert np.allclose(t.Areas(a.path).world, a.world)


def test_a_moved_map_with_nothing_new_leaves_her_place_as_it_was(tmp_path, monkeypatch):
    g, a, go = _wide(tmp_path, monkeypatch)
    a.refused.append([900.0, 50.0])
    r = go(move_map=True)
    assert not r["ok"] and r["walking"] and g.state == "walk"
    assert a.her is None and np.allclose(a.world, [0.0, 0.0], atol=1)
    assert np.allclose(t.Areas(a.path).world, [0.0, 0.0], atol=1)


def test_a_helper_that_cannot_move_the_map_changes_nothing(tmp_path, monkeypatch):
    g, a, go = _wide(tmp_path, monkeypatch, can_drag=False)
    r = go(move_map=True)
    assert not r["ok"] and r["walking"] and g.state == "walk" and np.allclose(a.world, [0.0, 0.0])  # fmt: skip


def test_moved_too_far_to_know_where_nothing_is_clicked(tmp_path, monkeypatch):
    g, a, go = _wide(tmp_path, monkeypatch, slip=2.2)
    r = go(move_map=True)
    assert not any(act == "click" for act, _ in g.sent) or r["ok"] is False
    assert a.her is None and np.allclose(a.world, [0.0, 0.0], atol=1)


def test_a_very_slow_map_never_gets_the_menu_on_top(tmp_path, monkeypatch):
    """2026-12-28: "the walking screen is not back" ended a run, she stood there unhurt."""
    _patch(monkeypatch)
    now, closing = [0.0], [None]

    class Slow(_Game):
        def send(self, action, **k):
            was = self.state
            r = super().send(action, **k)
            if was == "map" and self.state == "walk":
                self.state, closing[0] = "closing", now[0] + 7.0
            elif was == "closing" and k.get("name") == "escape":
                self.state = "menu"
            return r

        def shot(self):
            if self.state == "closing" and now[0] >= closing[0]:
                self.state = "walk"
            return self.state

    g, areas = Slow(panel=False), t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, ICONS, areas, lambda im: im == "walk", lambda s: now.__setitem__(0, now[0] + s))  # fmt: skip
    assert not r["ok"] and r["walking"] and g.state == "walk"


def _rocks(tmp_path, monkeypatch, places, jumps, on_map=None):
    """She gets stuck in rocks again and again: the areas she lands in."""
    _patch(monkeypatch)
    a = t.Areas(tmp_path / "a.json")
    for p in places:
        a.moved(p)

    def shown(*_):
        return [tuple(np.subtract(p, a.world) + t.PLAYER) for p in on_map or places]

    monkeypatch.setattr(t, "find_waypoints", shown)
    out = []
    for _ in range(jumps):
        g = _Game()
        r = t.go(g.send, g.shot, ICONS, a, lambda img: img == "walk", lambda s: None, stuck=True)  # fmt: skip
        out.append(a.area if r["ok"] else None)
        a = t.Areas(a.path)  # each run reads it again
    return out, a


def test_out_of_the_rocks_never_leads_back_into_the_rocks_just_left(tmp_path, monkeypatch):  # fmt: skip
    """Live, 2026-12-29: 48, 49, 48, 49, and one new square in 5 minutes."""
    places = [[0.0, 0.0], [150.0, 0.0], [0.0, 220.0]]
    out, a = _rocks(tmp_path, monkeypatch, places, 5)
    assert None not in out
    assert all(out[i] != out[i + 2] for i in range(3)), (
        out
    )  # all rocky: in turn, not to and fro
    a.brought(12.0)  # she found a way here after all
    assert a.area not in a.rough


def test_out_of_the_rocks_a_new_place_comes_before_a_rocky_one(tmp_path, monkeypatch):
    places = [[0.0, 0.0], [150.0, 0.0]]
    out, _ = _rocks(tmp_path, monkeypatch, places, 1, on_map=[*places, [150.0, 200.0]])
    assert out == [3]
