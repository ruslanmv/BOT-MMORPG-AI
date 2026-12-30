"""The explorer that walks without stopping, in the made-up world with a fake helper and a fake clock (no game)."""

import ast
import math
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path[:0] = [
    str(Path(__file__).resolve().parents[1] / "devtools" / d)
    for d in ("outdoor_map", "pc_control")
]
import calibrate  # noqa: E402
import drive_explore as de  # noqa: E402
import memory  # noqa: E402
import register as rg  # noqa: E402
import pretend  # noqa: E402

PLAIN = np.random.default_rng(5).integers(0, 255, (140, 240, 3), np.uint8)


class World(pretend.World):
    """Time belongs to the world: driven keys walk while it passes and are let go when nobody renews them."""

    held, until = (), 0.0

    def go(self, dt):
        for _ in range(max(1, round(dt / 0.05))):
            self.t += 0.05
            if self.held and self.t < self.until:
                way = math.radians(pretend.NAMES[self.held] + self.cam)
                q = (
                    self.pos
                    + np.array([math.sin(way), -math.cos(way)]) * pretend.SPEED * 0.05
                )
                self.pos = q if self.free(q) else self.pos
                self.swim = self.wet(self.pos)

    def send(self, what, watch=None, **k):
        if what != "drive":
            self.held = ()
            return super().send(what, watch, **k)
        self.go(0.05)
        self.sent.append((what, k))
        self.held, self.until = (
            (k["keys"] or "").replace("+shift", "") or (),
            self.t + min(1.5, k["seconds"]),
        )
        if k.get("turn") and self.held and self.can_turn:
            self.cam = (self.cam + k["turn"] / 11.5 * self.gain) % 360
            return {"ok": True, "turned": k["turn"]}
        return {"ok": True}


FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)
GONE = np.full((10, 200, 3), (60, 60, 60), np.uint8)  # no bar to be seen
LOW = GONE.copy()
LOW[:, :50] = (60, 60, 230)  # a quarter left: the bar is short and red
FLASH = np.full((10, 200, 3), (60, 60, 230), np.uint8)  # an implausibly solid red box


def _run(
    tmp_path,
    seed,
    seconds,
    memory=None,
    start=None,
    blank=(),
    hurt=(),
    red=(),
    gone=(),
    red_box=FLASH,
    **more,
):
    w = World(seed, start=start)
    looks = [0]

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        looks[0] += 1
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = 0 if w.swim or looks[0] in hurt else PLAIN
        return full

    def crop(_full=None):
        return np.zeros((192, 192, 3), np.uint8) if looks[0] in blank else w.crop()

    cal = types.SimpleNamespace(
        crop=crop,
        boxes=lambda _f: {
            "health": GONE if looks[0] in gone else red_box if looks[0] in red else FULL
        },
        layout=None,
    )
    a = types.SimpleNamespace(memory=memory, out=tmp_path, seconds=seconds, **more)
    stream = types.SimpleNamespace(latest=latest)
    return w, de.run(a, cal, w.send, stream, clock=lambda: w.t, sleep=w.go)


def test_it_walks_without_stopping_and_lets_go_at_the_end(tmp_path):
    w, s = _run(tmp_path, 1, 40)
    assert s["stopped"] == "time is up" and s["new_squares_per_minute"] > 12
    assert w.held == () and not w.swim


def test_one_unreadable_minimap_and_one_flash_do_not_end_the_run(tmp_path):
    _, s = _run(tmp_path, 1, 20, blank=(12,), hurt=(25,))
    assert s["stopped"] == "time is up" and s["recoveries_located_again"] >= 1


def test_an_unknown_place_never_overwrites_the_saved_map(tmp_path):
    mem = tmp_path / "area"
    _run(tmp_path, 1, 8, memory=str(mem))
    before = mem.with_suffix(".npz").read_bytes()
    _, s = _run(tmp_path, 2, 8, memory=str(mem))
    assert "old one is kept" in s["memory"]
    assert mem.with_suffix(".npz").read_bytes() == before
    assert (tmp_path / "area-2.npz").exists()


def test_a_target_that_comes_closer_is_kept(tmp_path):
    """2026-12-27: the distance was refreshed and compared again a second later, so every target was given up."""
    _run(tmp_path, 1, 40)
    rows = [json.loads(x) for x in (tmp_path / "steps.jsonl").read_text().splitlines()]
    targets = [tuple(r["target"]) for r in rows if r["target"]]
    longest = max(targets.count(t) for t in set(targets))
    assert longest >= 15  # seconds with the same target


def test_only_the_owner_confirms_and_every_short_walk_is_watched(tmp_path):
    source = Path(de.__file__).read_text(encoding="utf-8")
    assert "confirmed = True" not in source and "need_confirmed()" in source
    holds = [
        c
        for c in ast.walk(ast.parse(source))
        if isinstance(c, ast.Call)
        and getattr(c.func, "id", "") == "send"
        and c.args[0].value == "hold"
    ]
    assert len(holds) >= 2 and all(
        "watch" in {k.arg for k in c.keywords} for c in holds
    )
    assert calibrate.Calibration.confirmed is False


def test_a_place_that_looks_alike_far_away_is_not_believed(tmp_path):
    """2026-12-27: a full match had no limit, so a twin of this place far away would have been taken as a jump."""
    w = World(1)
    first = rg.look(w.crop())
    loc = memory.Localizer(first, (0.0, 0.0))
    loc._keep(
        first, np.array([200.0, 0.0])
    )  # the same picture, known from somewhere else too
    loc.pos = np.array([195.0, 0.0])
    assert np.allclose(loc.locate(first, keep=False, reach=20.0), (200, 0), atol=1)
    loc.pos = np.array([100.0, 0.0])
    assert loc.locate(first, keep=False, reach=20.0) is None and np.allclose(
        loc.pos, (100, 0)
    )
    assert (
        loc.locate(first, keep=False) is not None
    )  # the start of a run can be anywhere


def test_whole_pictures_are_saved_only_when_asked_and_by_the_clock(
    tmp_path, monkeypatch
):
    (tmp_path / "a").mkdir()
    _run(tmp_path / "a", 1, 10)
    assert not (tmp_path / "a" / "pictures").exists()
    keep = types.SimpleNamespace
    monkeypatch.setattr(
        types,
        "SimpleNamespace",
        lambda **k: keep(**(k | ({"pictures": 3} if "seconds" in k else {}))),
    )
    _run(tmp_path, 1, 12)
    assert len(list((tmp_path / "pictures").glob("*.png"))) == 3


@pytest.mark.parametrize("health,presses", [(0.9, 2), (0.4, 0)])
def test_a_chest_is_opened_at_most_twice_and_only_when_healthy(
    tmp_path, monkeypatch, health, presses
):
    import detect
    import explore_live as ex
    import prompts

    keep, sent = types.SimpleNamespace, []
    monkeypatch.setattr(
        types,
        "SimpleNamespace",
        lambda **k: keep(
            **(
                k
                | (
                    {"chests": True, "calibration": str(tmp_path / "c.json")}
                    if "seconds" in k
                    else {}
                )
            )
        ),
    )
    monkeypatch.setattr(prompts, "checked", lambda folder, kinds: {"chest"})
    monkeypatch.setattr(detect, "f_prompt", lambda full: (0, 0, 1.0))
    monkeypatch.setattr(
        detect, "prompt_crop", lambda full, at: np.zeros((48, 320, 3), np.uint8)
    )
    monkeypatch.setattr(detect, "prompt_kind", lambda row, kinds: "chest")
    monkeypatch.setattr(ex, "health", lambda full, cal: health)
    monkeypatch.setattr(
        World,
        "send",
        (
            lambda old: (
                lambda self, act, **kw: (
                    sent.append((act, kw.get("name"))) or old(self, act, **kw)
                )
            )
        )(World.send),
    )
    _run(tmp_path, 1, 6)
    assert sent.count(("key", "f")) == presses


def test_nothing_new_for_a_minute_means_leaving_along_the_old_trail(
    tmp_path, monkeypatch
):
    real = memory.Coverage.walk
    monkeypatch.setattr(
        memory.Coverage, "walk", lambda self, a, b: real(self, a, b) * 0
    )  # as if all of it was known
    monkeypatch.setattr(de.ex, "road_step", lambda *a, **k: None)  # no road in sight
    _, s = _run(tmp_path, 1, 85)
    assert "error" not in s["stopped"], s["stopped"]
    assert s["routes_out"]["taken"] >= 1


def test_looks_for_the_chest_detector_are_kept_only_when_asked_for(
    tmp_path, monkeypatch
):
    import detect

    out = tmp_path / ".dev-data" / "run"
    out.mkdir(parents=True)
    seen = [0]

    def prompt(full):
        seen[0] += 1
        return (0, 0, 1.0) if seen[0] > 45 else None

    monkeypatch.setattr(detect, "f_prompt", prompt)
    monkeypatch.setattr(
        detect, "prompt_crop", lambda full, at: np.zeros((48, 320, 3), np.uint8)
    )
    monkeypatch.setattr(detect, "prompt_kind", lambda row, kinds: "chest")
    _, s = _run(out, 1, 20, looks=80.0)
    rows = [json.loads(x) for x in (out / "looks" / "looks.jsonl").read_text().splitlines()]  # fmt: skip
    chests = [r for r in rows if r["label"] == "chest"]
    assert len(chests) == s["chest_looks"]["chest"] >= 5
    assert all((out / "looks" / r["file"]).exists() for r in rows)
    assert all(0.3 < r["x"] < 0.7 for r in chests)  # it walked straight to it
    seen[0] = 0
    (tmp_path / "plain").mkdir()
    _, s = _run(tmp_path / "plain", 1, 8)
    assert "chest_looks" not in s and not (tmp_path / "plain" / "looks").exists()


def test_a_health_bar_that_stays_unreadable_ends_the_run_without_fighting_switched_on(
    tmp_path,
):
    """2026-12-27: survival mode only watches while fighting is off, so nothing stopped the run without a readable bar."""
    w, s = _run(tmp_path, 1, 20, gone=(20,))
    assert s["stopped"] == "time is up"  # one flash is not low health
    (tmp_path / "b").mkdir()
    w, s = _run(tmp_path / "b", 1, 20, gone=range(20, 999))
    assert s["stopped"] == "health cannot be read" and w.held == ()
    assert s["minutes"] < 0.3


def test_a_short_red_bar_stops_the_run_as_low_health(tmp_path):
    w, s = _run(tmp_path, 1, 20, red=range(20, 999), red_box=LOW)
    assert "health is low" in s["stopped"] or "health went down" in s["stopped"]
    assert w.held == () and s["minutes"] < 0.3


def test_missing_bar_and_changed_hud_never_trigger_rock_escape(tmp_path):
    # Lose both after the first frame. Even the obstacle labels must stay clean.
    seen = []
    tries = types.SimpleNamespace(
        drop=lambda: seen.append("drop"),
        look=lambda *a, **k: seen.append("look"),
    )
    hidden = range(2, 100)
    w, s = _run(
        tmp_path,
        1,
        8,
        hurt=hidden,
        red=hidden,
        red_box=np.zeros_like(FULL),
        tries=tries,
    )
    assert s["stopped"] == "health cannot be read"
    assert w.sent and all(act == "drive" and not k["keys"] for act, k in w.sent)
    assert seen and set(seen) == {"drop"}


def test_a_partial_red_bar_stops_the_walk(tmp_path):
    low = np.zeros_like(FLASH)
    low[:, :40] = FLASH[:, :40]
    w, s = _run(tmp_path, 1, 5, red=range(2, 100), red_box=low)
    assert s["stopped"].startswith("health is low (0.2)") and not w.held


def test_one_low_frame_pauses_before_healing_then_resumes(tmp_path):
    w, s = _run(tmp_path, 1, 4, red=(2,), red_box=LOW, healer=4)
    assert s["stopped"] == "time is up"
    assert w.sent[0][0] == "drive" and not w.sent[0][1]["keys"]
    assert all(act == "drive" for act, _ in w.sent)
    assert any(k["keys"] for _, k in w.sent)


def test_low_twice_stops_before_a_healer_can_press_anything(tmp_path):
    w, s = _run(tmp_path, 1, 6, red=(2, 3), red_box=LOW, healer=4)
    assert s["stopped"].startswith("health is low") and w.held == ()
    # just hit, so it may walk away; never a healer, skill or attack
    assert w.sent and {act for act, _ in w.sent} <= {"drive"}
    saved = list((tmp_path / "low_health").glob("*.png"))  # to check the reader later
    assert len(saved) == 2 and de.cv2.imread(str(saved[0])).shape == (1080, 1920, 3)


def test_unknown_between_lows_breaks_the_pair_but_timeout_still_stops(tmp_path):
    w, s = _run(tmp_path, 1, 5, red=range(2, 20, 2), red_box=LOW, gone=range(3, 20, 2))
    assert s["stopped"] == "health cannot be read"
    assert w.sent and all(act == "drive" and not k["keys"] for act, k in w.sent)


def test_low_at_start_never_sends_movement_or_healing(tmp_path):
    w, s = _run(tmp_path, 1, 5, red=(1,), red_box=LOW, healer=4)
    assert s["stopped"].startswith("health is low")
    assert w.sent and all(act == "drive" and not k["keys"] for act, k in w.sent)


def test_missing_at_start_refuses_after_the_initial_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(de.ex, "first_health_frame", lambda *_: (None, None))
    w, s = _run(tmp_path, 1, 5)
    assert s["stopped"] == "health cannot be read"
    assert w.sent and all(act == "drive" and not k["keys"] for act, k in w.sent)


def test_startup_uses_the_walking_screen_with_the_first_readable_bar(tmp_path):
    w, s = _run(tmp_path, 1, 3, hurt=(1,), gone=(1,))
    assert s["stopped"] == "time is up"
    assert any(k["keys"] for act, k in w.sent if act == "drive")


def test_flat_first_hud_cannot_authorize_actions(tmp_path):
    w, s = _run(tmp_path, 1, 3, hurt=(1,), healer=4)
    assert "walking screen" in s["stopped"]
    assert all(act == "drive" and not k["keys"] for act, k in w.sent)


def test_sudden_underread_cannot_send_healing_keys(tmp_path):
    partial = GONE.copy()
    partial[:, :70] = FULL[:, :70]  # 35% after a full bar
    w, s = _run(tmp_path, 1, 4, red=(2,), red_box=partial, healer=4)
    assert s["stopped"] == "time is up"
    assert all(act == "drive" for act, _ in w.sent)


def test_missing_bar_during_rock_escape_prevents_the_next_hold(tmp_path):
    # Two climbing frames, then the bar vanishes after letting go of the rock.
    w, s = _run(tmp_path, 1, 8, hurt=range(2, 100), red=range(4, 100))
    assert s["stopped"] == "health cannot be read"
    assert [act for act, _ in w.sent if act != "drive"] == ["key"]
    assert not w.held


def test_nothing_new_with_a_road_in_sight_means_following_the_road_first(
    tmp_path, monkeypatch
):
    real = memory.Coverage.walk
    monkeypatch.setattr(
        memory.Coverage, "walk", lambda self, a, b: real(self, a, b) * 0
    )  # as if all of it was known
    monkeypatch.setattr(
        de.ex,
        "road_step",
        lambda crop, pos, *a, **k: (pos + (0.0, -25.0), pos + (0.0, -70.0)),
    )  # a road leading north
    _, s = _run(tmp_path, 1, 125)
    assert "error" not in s["stopped"], s["stopped"]
    assert s["roads"]["taken"] >= 1
    assert (
        s["roads"]["given_up"] >= 1
    )  # 45 s on it and nothing new: given up, the old trails come next


def test_nothing_new_for_minutes_with_teleport_on_jumps_to_a_new_area(
    tmp_path, monkeypatch
):
    real = memory.Coverage.walk
    monkeypatch.setattr(
        memory.Coverage, "walk", lambda self, a, b: real(self, a, b) * 0
    )  # as if all of it was known
    jumps = []

    def go(send, shot, icons, areas, walking, sleep):
        jumps.append(1)
        areas.moved([-300.0, 250.0])
        return {"ok": True, "why": "teleported", "area": areas.area}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    _, s = _run(tmp_path, 1, 200, memory=str(mem), teleport=True)
    assert jumps == [1] and s["stopped"].startswith("teleported"), s["stopped"]
    assert (tmp_path / "memory" / "area.json").exists()


def test_without_the_switch_it_never_teleports(tmp_path, monkeypatch):
    real = memory.Coverage.walk
    monkeypatch.setattr(
        memory.Coverage, "walk", lambda self, a, b: real(self, a, b) * 0
    )
    monkeypatch.setattr(
        de.tp,
        "go",
        lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("teleported without the switch")
        ),
    )
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    _, s = _run(tmp_path, 1, 200, memory=str(mem))
    assert "error" not in s["stopped"], s["stopped"]


def test_a_jump_that_ends_in_a_menu_ends_the_run(tmp_path, monkeypatch):
    real = memory.Coverage.walk
    monkeypatch.setattr(
        memory.Coverage, "walk", lambda self, a, b: real(self, a, b) * 0
    )
    monkeypatch.setattr(de, "TELEPORT_AFTER_S", 5.0)
    monkeypatch.setattr(
        de.tp, "go", lambda *a: {"ok": False, "why": "x", "walking": False}
    )
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    w, s = _run(tmp_path, 1, 60, memory=str(mem), teleport=True)
    assert "walking screen is not back" in s["stopped"] and w.held == ()


def test_doubt_about_a_way_prefers_another_one_but_never_forbids():
    import detect

    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)  # land everywhere
    cov, walls = memory.Coverage(), detect.Blocked()

    def way(**kw):
        return de.ex.choose(im, (0, 0), cov, 0, 90, None, kw.pop("stuck", {}), walls, **kw)[1]  # fmt: skip

    assert way() == 90 and way(doubt=[90]) != 90
    others = {w: 12.0 for w in range(0, 360, 45) if w != 90}
    assert way(stuck=others, doubt=[90]) == 90  # nothing else left: it still goes there


def test_a_doubt_never_sends_her_where_she_fell():
    import detect

    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    walls = detect.Blocked()
    walls.add((0, 0), 270)  # she fell there
    ahead = [w for w in range(0, 360, 45) if w not in (225, 270, 315)]
    way = de.ex.choose(im, (0, 0), memory.Coverage(), 0, 90, None, {}, walls, doubt=ahead)[1]  # fmt: skip
    assert way in ahead  # every other way is only perhaps a wall


def test_what_the_eyes_said_is_kept_for_the_place_and_the_newest_counts():
    here, seen = np.array([5.0, 5.0]), []
    seen.append((here.copy(), 90, True))
    assert de.remembered(seen, here + 3, 100) and not de.remembered(seen, here, 180)
    assert not de.remembered(seen, here + 9, 90)
    seen.append((here.copy(), 90, False))
    assert not de.remembered(seen, here, 90)


def test_the_way_eyes_need_every_approval_for_exactly_these_weights(tmp_path):
    import hashlib

    w = tmp_path / "way_eyes.pt"
    w.write_bytes(b"weights")
    yes = {"pass": True, "sha256": hashlib.sha256(b"weights").hexdigest()}

    def put(name, **more):
        (tmp_path / name).write_text(json.dumps(yes | more))
        return de.eyes_approved(w, tmp_path)

    ahead, sides = {"ways": "straight ahead"}, {"ways": "45 degrees left and right"}
    assert not put("passed.json")  # the picture test alone: only watching
    assert not put("looked_at.json", **ahead)  # the sides are not checked
    assert not put("looked_at_sides.json", **ahead)  # the same check twice
    assert put("looked_at_sides.json", **sides)
    assert not put("looked_at.json", **ahead | {"pass": False})
    assert put("looked_at.json", **ahead)
    w.write_bytes(b"trained again")
    assert not de.eyes_approved(w, tmp_path)


def test_the_way_eyes_may_steer_when_real_walks_say_they_are_right(tmp_path):
    import hashlib

    sys.path.append(str(Path(de.__file__).resolve().parents[1] / "outdoor_obstacles"))
    import walked

    good = [(0, True, True)] * 90 + [(0, True, False)] * 10 + [(0, False, False)] * 200
    good += [(45, True, True)] * 25 + [(-45, False, False)] * 90 + [(-45, False, True)] * 10  # fmt: skip
    w = tmp_path / "way_eyes.pt"
    w.write_bytes(b"weights")
    sha = {"sha256": hashlib.sha256(b"weights").hexdigest()}
    (tmp_path / "passed.json").write_text(json.dumps(sha | {"pass": True}))

    def approved(rows):
        ways = walked.judge(rows)
        yes = all(x["pass"] for x in ways.values())
        (tmp_path / "walked.json").write_text(json.dumps(sha | {"pass": yes, "ways": ways}))  # fmt: skip
        return de.eyes_approved(w, tmp_path)

    assert approved(good)
    assert not approved([r for r in good if r[0] == 0])  # nothing known about the sides
    assert not approved(good + [(0, False, True)] * 60)  # too many false alarms
    assert not approved(good[5:])  # fewer than 100 stuck moments
    assert approved(good)
    w.write_bytes(b"trained again")
    assert not de.eyes_approved(w, tmp_path)


def test_her_own_trail_catches_way_eyes_that_are_wrong():
    import eyes_guard

    def says(*shut):
        return {"ways": {s: {"says_closed": s in shut} for s in (-45, 0, 45)}}

    g = eyes_guard.Guard()
    for x in range(60):  # she walks east
        g.walked((float(x), 0.0))
    # looking back west: that way is free, and a rock beside it still counts
    assert g.hear(None, (59.0, 0.0), 270) is None
    got = g.hear(says(0, 45), (59.0, 0.0), 270)["ways"]
    assert not got[0]["says_closed"] and got[45]["says_closed"]
    for _ in range(20):  # the same place again and again is one mistake, not twenty
        g.hear(says(0), (59.0, 0.0), 270)
    assert not g.quiet and g.caught == 1
    for x in (50.0, 42.0, 34.0):  # wrong at four places: nothing they say counts
        g.hear(says(0), (x, 0.0), 270)
    assert g.quiet and g.times == 1 and g.hear(says(0), (20.0, 30.0), 0) is None
    for x in range(50, 8, -3):  # right about her trail again
        g.hear(says(), (float(x), 0.0), 270)
    assert not g.quiet and g.hear(says(0), (20.0, 30.0), 0)["ways"][0]["says_closed"]
    g.walked((500.0, 500.0))  # a teleport
    assert len(g.trail) == 1 and not g.known


@pytest.mark.parametrize("checked", [False, True])
def test_the_way_eyes_only_watch_until_their_test_has_passed(tmp_path, checked):
    eyes = types.SimpleNamespace(
        checked=checked,
        advice=lambda full: {
            "ways": {w: {"closed": 0.5, "says_closed": w < 0} for w in (-45, 0, 45)}
        },
    )
    _, s = _run(tmp_path, 1, 12, way_eyes=eyes)
    got = s["way_eyes"]
    assert got["asked"] == got["closed"] > 0
    assert got["only_watching"] is not checked and (got["used"] > 0) is checked


class Hunted:
    """One enemy that hits when close and follows as far as its leash. Its bar is seen only in front of the camera."""

    def __init__(self, w, at_s=6.0, speed=0.6, leash=14.0):
        self.w, self.at_s, self.speed, self.leash = w, at_s, speed, leash
        self.hp, self.at, self.home, self.next = 1.0, None, None, 0.0

    def tick(self):
        w = self.w
        if self.at is None and w.t > self.at_s:
            self.at = w.pos + np.array([3.0, 0.0])
            self.home, self.last, self.next = self.at.copy(), w.t, w.t
        if self.at is None:
            return
        d, dt = w.pos - self.at, w.t - self.last
        self.last = w.t
        far = np.hypot(*d)
        if far > 2.5 and np.hypot(*(w.pos - self.home)) < self.leash:
            self.at = self.at + d / far * min(far, self.speed * pretend.SPEED * dt)
        if far < 4.0 and w.t >= self.next:
            self.hp, self.next = self.hp - 0.1, w.t + 1.5

    def bars(self):
        if self.at is None:
            return []
        d = self.at - self.w.pos
        turn = (math.degrees(math.atan2(d[0], -d[1])) - self.w.cam + 180) % 360 - 180
        if abs(turn) > 38 or np.hypot(*d) > 25:
            return []
        x = 0.5 + turn / 80
        return [(x - 0.02, 0.3, x + 0.02, 0.31)]


def _step_run(tmp_path, monkeypatch, w, latest, cal) -> dict:
    """The older step explorer in the same made-up world, on the world's own clock."""
    stream = types.SimpleNamespace(latest=latest, close=lambda *a, **k: None)
    fakes = {"host": {"send": w.send}, "live_record": {"Stream": lambda *_: stream}}
    for name, has in fakes.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**has))
    clock = types.SimpleNamespace(perf_counter=lambda: w.t, sleep=w.go)
    monkeypatch.setattr(de.ex, "time", clock)
    said = []
    monkeypatch.setattr(de.ex, "print", lambda x, **_: said.append(x), raising=False)
    a = types.SimpleNamespace(
        exe="made-up", memory=None, out=tmp_path, steps=30, hold=2.0
    )
    assert de.ex.explore(a, cal) == 0
    return json.loads(said[-1])


def _hunted(tmp_path, monkeypatch, seed, steps=False, meetings=None, more=None, **kw):
    w = World(seed)
    foe = Hunted(w, **kw)

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        foe.tick()
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = 0 if w.swim else PLAIN
        return full

    def bar(_f):
        b = GONE.copy()
        b[:, : max(1, round(200 * foe.hp))] = FULL[0, 0] if foe.hp > 0.3 else LOW[0, 0]
        return {"health": b}

    monkeypatch.setattr(de.live.healthbar, "find", lambda full: foe.bars())
    cal = types.SimpleNamespace(crop=w.crop, boxes=bar, layout=None)
    if steps:
        return w, foe, _step_run(tmp_path, monkeypatch, w, latest, cal)
    a = types.SimpleNamespace(
        **{
            "memory": None,
            "out": tmp_path,
            "seconds": 40,
            "meetings": meetings,
            **(more or {}),
        }
    )
    s = de.run(a, cal, w.send, types.SimpleNamespace(latest=latest), clock=lambda: w.t, sleep=w.go)  # fmt: skip
    return w, foe, s


@pytest.mark.parametrize("seed", [2, 3, 6])
def test_hit_while_fighting_is_off_it_walks_away_and_never_attacks(
    tmp_path, monkeypatch, seed
):
    w, foe, s = _hunted(tmp_path, monkeypatch, seed)
    assert "health went down" in s["stopped"] and "walked away" in s["stopped"]
    assert np.hypot(*(foe.at - w.pos)) > 4.0 and w.held == () and not w.swim
    assert {act for act, _ in w.sent} <= {"drive", "hold", "key", "mouse"}  # no click
    assert all(k["name"] == "x" for act, k in w.sent if act == "key")
    left = foe.hp
    for _ in range(100):  # ten seconds later still nobody hits it
        w.go(0.1)
        foe.tick()
    assert foe.hp == left


def test_one_hit_below_the_floor_still_means_walking_away(tmp_path, monkeypatch):
    """#438 confirms low health before anything else; the character must still not stand beside the enemy (#437)."""
    hit = Hunted.tick

    def hard(self):
        before = self.hp
        hit(self)
        self.hp = 0.25 if self.hp < before == 1.0 else self.hp

    monkeypatch.setattr(Hunted, "tick", hard)
    w, foe, s = _hunted(tmp_path, monkeypatch, 3)
    assert "health is low" in s["stopped"] and "walked away" in s["stopped"]
    assert {act for act, _ in w.sent} <= {
        "drive",
        "hold",
        "key",
        "mouse",
    } and w.held == ()
    assert np.hypot(*(foe.at - w.pos)) > 4.0


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_step_explorer_walks_away_too(tmp_path, monkeypatch, seed):
    w, foe, s = _hunted(tmp_path, monkeypatch, seed, steps=True)
    assert "health went down" in s["stopped"] and "walked away" in s["stopped"]
    assert np.hypot(*(foe.at - w.pos)) > 4.0 and w.held == () and not w.swim
    assert {act for act, _ in w.sent} <= {"drive", "hold", "key", "mouse"}  # no click
    assert all(k["name"] == "x" for act, k in w.sent if act == "key")
    left = foe.hp
    for _ in range(100):
        w.go(0.1)
        foe.tick()
    assert foe.hp == left


def test_a_meeting_leaves_pictures_and_sends_no_extra_key(tmp_path, monkeypatch):
    sys.path.append(str(Path(de.__file__).parents[1] / "meeting_review"))
    from keep import Keeper

    monkeypatch.setattr(Hunted, "bars", lambda self: [(0.48, 0.3, 0.52, 0.31)] if self.at is not None else [])  # fmt: skip
    keep = Keeper(tmp_path / ".dev-data" / "meetings", run="r")
    w, _, s = _hunted(tmp_path, monkeypatch, 2, meetings=keep)
    assert keep.close() >= 1 and s["survival"]["fighting"] is False
    row = json.loads(next((tmp_path / ".dev-data").rglob("meeting.json")).read_text())
    assert row["only_watching"] is True and len(row["pictures"]) >= 1
    assert {act for act, _ in w.sent} <= {"drive", "hold", "key", "mouse"}


class Fight(Hunted):
    """The enemy can be beaten: ``hits`` clicks while it is in front and close. The fighter in slot 2 comes in with full health
    and loses ``strong`` per hit. A red bar cannot be read (as in the first live run, 2026-12-27)."""

    def __init__(self, w, hits=8, strong=0.05, **kw):
        super().__init__(w, **{"speed": 1.6, "leash": 1e9, **kw})
        self.left, self.strong, self.team, self.slot = hits, strong, {1: 1.0, 2: 1.0}, 1
        send = w.send

        def played(what, watch=None, **k):
            r = send(what, watch, **k)
            if what == "key" and k["name"] in "12":
                self.team[self.slot], self.slot = self.hp, int(k["name"])
                self.hp = self.team[self.slot]
            if what == "click" and self.bars() and np.hypot(*(self.at - w.pos)) < 5:
                self.left -= 1
                if self.left <= 0:
                    self.at, self.at_s = None, 1e9
            return r

        w.send = played

    def tick(self):
        before = self.hp
        super().tick()
        if self.hp < before and self.slot == 2:
            self.hp = before - self.strong


def _fight(tmp_path, monkeypatch, seed, level, mine=20, defend=2, focus=False, **kw):
    w = World(seed)
    foe = Fight(w, **kw)

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        foe.tick()
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = 0 if w.swim else PLAIN
        return full

    def bar(_f):
        b = GONE.copy()
        if foe.hp > 0.33:
            b[:, : round(200 * foe.hp)] = FULL[0, 0]
        return {"health": b}

    monkeypatch.setattr(de.live.healthbar, "find", lambda full, *_: foe.bars())
    cal = types.SimpleNamespace(crop=w.crop, boxes=bar, layout=None)
    reader = types.SimpleNamespace(look=lambda *_: None, level=lambda now: level)
    a = types.SimpleNamespace(memory=None, out=tmp_path, seconds=40, defend=defend, level=mine, reader=reader, focus=focus,
                              book=tmp_path / "fights.jsonl")  # fmt: skip
    s = de.run(a, cal, w.send, types.SimpleNamespace(latest=latest), clock=lambda: w.t, sleep=w.go)  # fmt: skip
    return w, foe, s


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_weak_enemy_is_fought_and_the_cost_is_learned(tmp_path, monkeypatch, seed):
    w, foe, s = _fight(tmp_path, monkeypatch, seed, level=10)
    r = s["walked_away"][-1]
    assert r["plan"].startswith("fight: level 10") and r["away"] and foe.at is None
    assert w.held == () and foe.hp > 0.4 and "fought back: nobody left" in s["stopped"]
    row = json.loads((tmp_path / "fights.jsonl").read_text().splitlines()[0])
    assert row["won"] and row["gap"] == -10 and row["enemies"] == 1
    assert row["way"] == "today" and row["seconds"] > 0 and row["health_start"] > 0.4


@pytest.mark.parametrize("level", [None, 60])
def test_an_unknown_or_far_stronger_enemy_means_running_first(tmp_path, monkeypatch, level):  # fmt: skip
    w, foe, s = _fight(tmp_path, monkeypatch, 2, level=level)
    r = s["walked_away"][-1]
    assert r["plan"].startswith("run")
    first_click = [i for i, (act, _) in enumerate(w.sent) if act == "click"][0]
    ran = [k for act, k in w.sent[:first_click] if act == "drive" and "walk away" in k.get("why", "")]  # fmt: skip
    assert len(ran) > 10 and "fought" in r  # it is faster: only then the last resort


def test_without_the_switch_it_never_clicks(tmp_path, monkeypatch):
    w, _, s = _fight(tmp_path, monkeypatch, 2, level=1, defend=0)
    assert {act for act, _ in w.sent} <= {"drive", "hold", "key", "mouse"}
    assert "plan" not in s["walked_away"][-1]


def test_a_fight_that_goes_badly_is_left(tmp_path, monkeypatch):
    w, foe, s = _fight(tmp_path, monkeypatch, 3, level=10, hits=99, strong=0.2, speed=0.6, leash=14.0)  # fmt: skip
    r = s["walked_away"][-1]
    assert r["fought"]["end"] == "too weak" and foe.hp > 0  # it left in time
    for _ in range(100):
        w.go(0.1)
        foe.tick()
    assert foe.hp > 0
    last_click = max(i for i, (act, _) in enumerate(w.sent) if act == "click")
    assert any(act == "drive" and k.get("keys") for act, k in w.sent[last_click:])
    assert not json.loads((tmp_path / "fights.jsonl").read_text())["won"]


def _sideways(w):
    """Share of the driven steps on which the keys were not straight ahead."""
    keys = [k["keys"] for act, k in w.sent if act == "drive" and k.get("keys")]
    return sum(k != "w" for k in keys) / len(keys)


def test_held_way_updates_keys_on_first_picture_after_the_turn(tmp_path, monkeypatch):
    # East is D before a right turn, then W even while the planner holds east.
    monkeypatch.setattr(de.ex, "choose", lambda *a, **k: (1, 90))
    w, s = _run(tmp_path, 1, 5)
    drives = [k for act, k in w.sent if act == "drive" and k.get("keys")]
    first = next(i for i, d in enumerate(drives) if d.get("turn"))
    assert drives[first]["keys"] == "d"
    assert drives[first + 1]["keys"] == "w"
    assert all(d["keys"] == "w" for d in drives[first + 1 :])
    assert s["camera"]["non_w_share"] == round(_sideways(w), 3)
    assert not w.held


def test_the_camera_follows_the_way_and_the_keys_stay_down(tmp_path):
    """The owner, 2026-12-27: walking sideways, the character does not see where it goes."""
    w, s = _run(tmp_path, 1, 40)
    assert s["camera"]["helper_can_turn"] and s["camera"]["turns"] < 25
    assert _sideways(w) < 0.3 and s["new_squares_per_minute"] > 12
    turns = [k for act, k in w.sent if act == "drive" and k.get("turn")]
    assert turns and all(k["keys"] and abs(k["turn"]) <= 1600 for k in turns)


def test_an_old_helper_or_the_switch_means_walking_as_before(tmp_path):
    w, s = _run(tmp_path, 1, 20, still_camera=True)
    assert not any("turn" in k for _, k in w.sent) and not s["camera"]["forward"]
    w = World(1)
    w.can_turn = False
    cal = types.SimpleNamespace(crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None)  # fmt: skip

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = PLAIN
        return full

    a = types.SimpleNamespace(memory=None, out=tmp_path, seconds=20)
    s = de.run(a, cal, w.send, types.SimpleNamespace(latest=latest), clock=lambda: w.t, sleep=w.go)  # fmt: skip
    assert s["stopped"] == "time is up" and s["camera"]["helper_can_turn"] is False
    assert s["new_squares_per_minute"] > 12


def test_a_turn_is_whole_and_goes_the_short_way_round():
    assert de.turn_for(0, 10) == 0
    assert de.turn_for(20, 340) > 0 > de.turn_for(340, 20)
    assert abs(de.turn_for(180, 0)) == round(de.TURN_MOST * de.COUNTS_PER_DEGREE)


@pytest.mark.parametrize("case", ["new", "known", "unreadable"])
def test_lost_in_the_first_seconds_of_a_new_map_begins_it_again(tmp_path, monkeypatch, case):  # fmt: skip
    """Practice area 614 (AI Video Studio session, 2026-12-27): with one key picture the place was lost after seconds.
    A known map is never begun again (its places would no longer fit), and never from a picture without marks."""
    mem = str(tmp_path / "area") if case == "known" else None
    if mem:
        _run(tmp_path, 1, 8, memory=mem)
    crop, elsewhere = World.crop, np.array([250.0, -250.0])

    def moved(self, _full=None):  # after a second nothing on the map looks like before
        if self.t < 1.2:
            return crop(self)
        if case == "unreadable":
            return np.zeros((192, 192, 3), np.uint8)
        self.pos = self.pos + elsewhere
        out = crop(self)
        self.pos = self.pos - elsewhere
        return out

    monkeypatch.setattr(World, "crop", moved)
    _, s = _run(tmp_path, 1, 20, memory=mem)
    if case == "new":
        assert s["stopped"] == "time is up" and s["map_begun_again"] == 1
    else:
        assert "lost" in s["stopped"] and s["map_begun_again"] == 0


def test_a_way_that_changes_all_the_time_does_not_make_the_camera_swing(tmp_path, monkeypatch):  # fmt: skip
    """First live run, 2026-12-27: the way changed 47 times in 179 s; 186 turns, and still 69% of the looks were sideways."""
    choose, n = de.ex.choose, [0]

    def jumpy(*a, **k):
        n[0] += 1
        best = choose(*a, **k)
        return best if best is None else (best[0], (0, 135, 45, 180)[n[0] // 2 % 4])

    monkeypatch.setattr(de.ex, "choose", jumpy)
    _, s = _run(tmp_path, 1, 40)
    assert s["camera"]["turns"] <= 40 / de.KEEP_WAY_S + 2
    assert s["camera"]["looks_sideways"] < 0.3


def test_faint_marks_are_only_looked_for_when_asked(tmp_path, monkeypatch):
    import register as rg

    asked, real = [], rg.look

    def look(crop, rules=rg.Rules(), faint=False):
        asked.append(faint)
        return real(crop, rules, faint)

    monkeypatch.setattr(rg, "look", look)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    _run(tmp_path / "a", 1, 4)
    assert asked and not any(asked)
    asked.clear()
    _run(tmp_path / "b", 1, 4, faint_marks=True)
    assert asked and all(asked)


@pytest.mark.parametrize("switch", [True, False])
def test_no_way_out_of_the_rocks_jumps_away_once(tmp_path, monkeypatch, switch):
    """First night run, 2026-12-28: boxed in by rocks from the start, and the next run would begin on the same spot."""
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(stuck)
        areas.moved([-300.0, 250.0])
        return {"ok": True, "why": "teleported", "walking": True, "area": areas.area}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    w, s = _run(tmp_path, 1, 60, memory=str(mem), teleport=switch, hurt=range(3, 999))
    assert w.held == ()
    if switch:
        assert jumps == [True] and s["stopped"].startswith("teleported to a new area")
    else:
        assert not jumps and "could not leave the rocks" in s["stopped"]


def test_the_last_way_out_does_not_wait_for_the_minute_between_jumps(
    tmp_path, monkeypatch
):
    """Night of 2026-12-28, 03:06: a jump had failed at 0.6 s, half a minute later she hung on a rock, and the run just ended."""
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(stuck)
        return {"ok": stuck, "why": "x", "walking": True, "area": areas.area}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    a = de.tp.Areas(mem.parent / "area.json")
    a.used_up()  # so the run begins with a jump
    _, s = _run(tmp_path, 1, 60, memory=str(mem), teleport=True, hurt=range(60, 999))
    assert jumps == [False, True] and "teleported" in s["stopped"]
    rows = [json.loads(x) for x in next(tmp_path.rglob("not_walking.jsonl")).read_text().splitlines()]  # fmt: skip
    assert len(rows[-1]["scores"]) == 5 and max(rows[-1]["scores"]) < 0.55 and not rows[-1]["left"]  # fmt: skip
    assert list(tmp_path.rglob("not_walking_*_corner.png"))
    assert list(tmp_path.rglob("walking_*_corner.png"))


@pytest.mark.parametrize("switch", [True, False])
def test_an_enemy_that_cannot_be_outrun_means_teleporting_away(tmp_path, monkeypatch, switch):  # fmt: skip
    """First night, 2026-12-28: it followed her for 40 seconds and took more than half of her health."""
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(stuck)
        return {"ok": True, "why": "teleported", "walking": True, "area": 5}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    w, foe, s = _hunted(tmp_path, monkeypatch, 2, speed=2.5, leash=1e9, more={"memory": str(mem), "teleport": switch})  # fmt: skip
    r = s["walked_away"][-1]
    assert not r["away"] and w.held == (), r
    assert jumps == ([True] if switch else [])
    if switch:
        assert s["teleports"] == {"tried": 1, "worked": 1}
        assert "teleported away (area 5)" in s["stopped"] and r["seconds"] < 16


@pytest.mark.parametrize("every,jumped", [(16, True), (250, False)])
def test_climbing_again_and_again_means_another_place(tmp_path, monkeypatch, every, jumped):  # fmt: skip
    """First night, 2026-12-28: 17 climbs in 2.6 minutes, each one left, and only 9 new squares."""
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(stuck)
        return {"ok": True, "why": "teleported", "walking": True, "area": 5}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    climbing = {k + i for k in range(10, 4000, every) for i in range(3)}
    w, s = _run(tmp_path, 1, 90, memory=str(mem), teleport=True, hurt=climbing)
    assert 0 < s["climbs"] <= s["recoveries"] == s["climbs"] + s["map_lost_moments"]
    assert bool(jumps) == jumped and w.held == ()
    assert s["stopped"].startswith("teleported to a new area") == jumped


class Resting(Hunted):
    """Camps that stand still. Counts the moments in which she comes so near that they would notice her."""

    def __init__(self, w, near=7.0, seed=0):
        super().__init__(w)
        turn = np.random.default_rng(seed).uniform(0, 2 * np.pi, 40)
        far = np.random.default_rng(seed + 1).uniform(25, 110, 40)
        self.camps = w.pos + np.stack([np.cos(turn) * far, np.sin(turn) * far], 1)
        self.near, self.noticed = near, set()

    def tick(self):
        far = np.hypot(*(self.camps - self.w.pos).T)
        self.noticed |= set(np.flatnonzero(far < self.near))

    def bars(self):
        d = self.camps - self.w.pos
        turn = (
            np.degrees(np.arctan2(d[:, 0], -d[:, 1])) - self.w.cam + 180
        ) % 360 - 180
        at = 0.5 + turn[(abs(turn) < 38) & (np.hypot(*d.T) < 14)] / 80
        return [(x - 0.02, 0.3, x + 0.02, 0.31) for x in at]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_room_for_enemies_means_fewer_notice_her(tmp_path, monkeypatch, seed):
    """Pretend hours, 2026-12-28: leaving room helps more than every way of running."""
    seen = {}
    monkeypatch.setitem(globals(), "Hunted", lambda w: Resting(w, seed=seed))
    for room in (0, 1):
        (tmp_path / str(room)).mkdir()
        w, foe, s = _hunted(tmp_path / str(room), monkeypatch, seed, more={"room": room})  # fmt: skip
        seen[room] = (len(foe.noticed), s["new_squares"], s["enemies"])
        assert w.held == ()
    print("ROOM", seed, seen)
    assert seen[0][2]["turned_away"] == 0 < seen[1][2]["turned_away"]
    assert seen[1][0] <= seen[0][0]


def test_a_trickle_of_new_squares_means_the_area_is_used_up():
    fresh, trickle = np.arange(0, 300, 4.0), np.arange(0, 300, 10.0)
    assert not de.used_up(100, []) and de.used_up(151, [])
    assert not de.used_up(200, [t for t in fresh if t <= 200])
    assert de.used_up(200, [t for t in trickle if t <= 200])


@pytest.mark.parametrize("limit,jumped", [(9999, True), (0, False)])
def test_used_up_area_jumps_to_another_one(tmp_path, monkeypatch, limit, jumped):
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(stuck)
        return {"ok": True, "why": "teleported", "walking": True, "area": 5}

    monkeypatch.setattr(de.tp, "go", go)
    monkeypatch.setattr(de, "USED_UP_S", 20.0)
    monkeypatch.setattr(de, "USED_UP", limit)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    w, s = _run(tmp_path, 1, 40, memory=str(mem), teleport=True)
    assert jumps == ([False] if jumped else []) and w.held == ()
    assert ("teleported to a new area" in s["stopped"]) == jumped


def test_a_used_up_area_is_left_at_the_start_of_the_next_run(tmp_path, monkeypatch):
    """Night of 2026-12-28, 02:15 and 02:20: 7.8 and 5.6 new squares a minute in the same area, and each run waited again."""
    jumps, ok = [], [False]

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(areas.area)
        return {"ok": ok[0], "why": "x", "walking": True, "area": 5}

    monkeypatch.setattr(de.tp, "go", go)
    monkeypatch.setattr(de, "USED_UP_S", 20.0)
    monkeypatch.setattr(de, "USED_UP", 9999)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    _, s = _run(tmp_path, 1, 30, memory=str(mem), teleport=True)
    assert s["area_used_up"] and jumps == [0]
    monkeypatch.setattr(de, "USED_UP_S", 9999.0)
    _, s = _run(tmp_path, 1, 15, memory=str(mem), teleport=True)
    assert (
        jumps == [0, 0] and s["stopped"] == "time is up"
    )  # tried once, then walked on
    ok[0] = True
    _, s = _run(tmp_path, 1, 15, memory=str(mem), teleport=True)
    assert "teleported to a new area" in s["stopped"] and s["minutes"] < 0.2


def test_a_stop_on_the_way_jumps_on_at_once(tmp_path, monkeypatch):
    """Night of 2026-12-28, 03:39 and 03:42: two hops to a known place, and each time she first walked 90 seconds in old ground."""
    jumps = []

    def go(send, shot, icons, areas, walking, sleep, stuck=False, known=False):
        jumps.append(areas.area)
        return {"ok": True, "why": "teleported", "walking": True, "area": 5}

    monkeypatch.setattr(de.tp, "go", go)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    de.tp.Areas(mem.parent / "area.json").moved([300.0, 0.0], on_the_way=True)
    _, s = _run(tmp_path, 1, 30, memory=str(mem), teleport=True)
    assert jumps == [1] and s["minutes"] < 0.2
    assert not s[
        "area_used_up"
    ]  # she did not walk there, so it says nothing about the ground


def test_a_jump_that_does_not_come_back_leaves_its_last_picture(tmp_path, monkeypatch):
    """Night of 2026-12-28, 03:47: nobody could say whether the map was open or the game was still loading."""
    monkeypatch.setattr(de.tp, "go", lambda *a, **k: {"ok": False, "why": "x", "walking": False})  # fmt: skip
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    de.tp.Areas(mem.parent / "area.json").used_up()
    _, s = _run(tmp_path, 1, 30, memory=str(mem), teleport=True)
    assert "the walking screen is not back" in s["stopped"]
    assert list(tmp_path.rglob("jump_end_*.jpg"))


def test_used_up_and_no_way_out_ends_the_run_for_a_statue(tmp_path, monkeypatch):
    """Night of 2026-12-28, 05:14: five more minutes at Springvale with 0 new squares, though no waypoint led out."""
    monkeypatch.setattr(de.tp, "go", lambda *a, **k: {"ok": False, "why": de.tp.NO_WAY + " (10 on screen)", "walking": True})  # fmt: skip
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    de.tp.Areas(mem.parent / "area.json").used_up()
    w, s = _run(tmp_path, 1, 30, memory=str(mem), teleport=True)
    assert "a statue is needed" in s["stopped"] and s["minutes"] < 0.2 and w.held == ()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_attacked_she_keeps_moving_while_looking_and_while_the_fighter_comes_in(tmp_path, monkeypatch, seed):  # fmt: skip
    """The owner, 2026-12-27: do not keep frozen while they are attacking you. Longest stand from the first hit to the first click."""
    longest, now, real = [0.0], [0.0], Fight.tick

    def tick(self):
        t, p = getattr(self, "then", (self.w.t, self.w.pos.copy()))
        clicked = any(act == "click" for act, _ in self.w.sent)
        stood = np.hypot(*(self.w.pos - p)) < 0.05 and self.hp < 1 and not clicked
        now[0] = now[0] + self.w.t - t if stood else 0.0
        longest[0] = max(longest[0], now[0])
        self.then = (self.w.t, self.w.pos.copy())
        real(self)

    monkeypatch.setattr(Fight, "tick", tick)
    _, _, s = _fight(tmp_path, monkeypatch, seed, 14)
    assert s["walked_away"][-1]["fought"]["clicks"] > 0
    print("LONGEST", seed, round(longest[0], 2))
    assert longest[0] <= 0.9


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_with_focus_a_weak_enemy_is_beaten_too(tmp_path, monkeypatch, seed):
    w, foe, s = _fight(tmp_path, monkeypatch, seed, 14, focus=True)
    f = s["walked_away"][-1]["fought"]
    print("FOCUS", seed, f)
    assert foe.at is None and f["end"] == "nobody left" and f["clicks"] >= 8


def test_with_focus_a_strong_enemy_ends_the_fight_in_time(tmp_path, monkeypatch):
    w, foe, s = _fight(tmp_path, monkeypatch, 1, 14, focus=True, hits=999, strong=0.2)
    f = s["walked_away"][-1]["fought"]
    print("FOCUS", f)
    assert f["end"] in ("too weak", "time is up") and foe.team.get(2, 1) > 0


@pytest.mark.parametrize("seed", [2, 3])
def test_hit_in_the_last_seconds_she_does_not_stop_there(tmp_path, monkeypatch, seed):
    """Night of 2026-12-28, 05:37: time was up just after the first small losses, and she stood there until the next run (94 to 77 %)."""

    class Weak(Hunted):
        def tick(self):
            before = self.hp
            super().tick()
            if self.hp < before:  # small hits, each too small for the alarm
                self.hp = before - 0.03

    monkeypatch.setattr(sys.modules[__name__], "Hunted", Weak)
    w, foe, s = _hunted(tmp_path, monkeypatch, seed, more={"seconds": 7})
    # away from it first (outrun, or the alarm and the walk away), then the end
    assert w.t > 12 and w.held == ()
    assert np.hypot(*(foe.at - w.pos)) > 4.0 and w.t < 7 + de.LATE_S + 45


@pytest.mark.parametrize("after", [(1.0, 0.8), (1.0, 0.15), (0.6, 1.0)])
def test_health_lost_without_an_enemy_closes_that_way_for_later_runs_too(tmp_path, monkeypatch, after):  # fmt: skip
    """The owner, 2026-12-28: never fall to death. Whoever fell once at a place does not walk off there again. A small fall, a
    deep one (the first low picture already lets go of the keys), and one that defeats her: the game puts the next character in."""

    class Fall(Hunted):
        def tick(self):
            self.hp = after[self.w.t > 6.0]

        def bars(self):
            return []

    monkeypatch.setattr(sys.modules[__name__], "Hunted", Fall)
    mem = tmp_path / "memory" / "main"
    mem.parent.mkdir()
    w, _, s = _hunted(tmp_path, monkeypatch, 2, more={"memory": str(mem)})
    (d,) = s["lost_health_unseen"]
    assert w.held == () and ("switched" in s["stopped"]) == (after[1] > after[0])
    walls = de.detect.Blocked()
    de.ex.open_map(str(mem), de.rg.look(w.crop(None)), de.memory.Coverage(), walls)
    assert d["way"] in walls.near(np.array(d["pos"]))


def test_health_lost_to_an_enemy_in_sight_closes_no_way(tmp_path, monkeypatch):
    class Seen(Hunted):
        def tick(self):
            if self.w.t > 6.0:
                self.hp = 0.8

        def bars(self):
            return [(0.48, 0.3, 0.52, 0.31)] if 3.0 < self.w.t < 8.0 else []

    monkeypatch.setattr(sys.modules[__name__], "Hunted", Seen)
    _, _, s = _hunted(tmp_path, monkeypatch, 2)
    assert "health went down" in s["stopped"] and s["lost_health_unseen"] == []


@pytest.mark.parametrize("follow", [True, False])
def test_one_stall_does_not_penalize_a_whole_route(tmp_path, monkeypatch, follow):
    # One confirmed wall, then normal movement. Free exploration keeps its
    # historical compass penalty. Both modes must remember the local wall.
    route_file = tmp_path / "line.json"
    route_file.write_text(json.dumps({"points": [[0, 0], [100, 0]]}))
    choices = []
    judge, choose = de.detect.Walk.judge, de.ex.choose
    hit = False

    def once(walk):
        nonlocal hit
        seen = judge(walk)
        if not hit and seen["why"] == "walking":
            seen.update(stuck=True, wall=True)
            hit = True
        return seen

    def observe(crop, pos, cov, cam, way, aim, stuck, walls, **kwargs):
        if hit:
            choices.append((dict(stuck), len(walls.walls)))
        return choose(crop, pos, cov, cam, way, aim, stuck, walls, **kwargs)

    monkeypatch.setattr(de.detect.Walk, "judge", once)
    monkeypatch.setattr(de.ex, "choose", observe)
    _, summary = _run(tmp_path, 1, 10, route=route_file if follow else None)
    assert summary["stopped"] == "time is up"
    assert len(choices) >= 2
    penalty, count = choices[0]
    assert penalty and count == 1
    assert choices[-1] == ({} if follow else penalty, 1)
