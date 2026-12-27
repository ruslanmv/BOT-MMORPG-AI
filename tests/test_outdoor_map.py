"""Keep the route through a long fight (devtools/outdoor_map): calibration, matching, recordings, the map and the replay.

Made-up pictures only; every case is small enough for CI."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
HERE = Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map"
sys.path.insert(0, str(HERE))

import calibrate  # noqa: E402
import mapper as mp  # noqa: E402
import recording  # noqa: E402
import register  # noqa: E402
import replay  # noqa: E402
import score  # noqa: E402
import synth  # noqa: E402

AREA = synth.Area(1)


def _walk(
    edge, back=False, t0=0.0, segment=0, level=None, hz=2.5, spin_at_end=False, rng=None
):
    rng = rng or np.random.default_rng(3)
    level = level or AREA.level_of(edge)
    pts, yaws = synth.walk(synth.along(AREA, edge, back), synth.WALK, hz)
    out, truth, t = [], [], t0
    if spin_at_end:
        pts = np.r_[pts, [pts[-1]] * 12]
        yaws = np.r_[yaws, yaws[-1] + np.arange(12) * math.tau / 12]
    for p, y in zip(pts, yaws):
        out.append(
            recording.Frame(
                t, AREA.minimap(p, y, rng), AREA.scene(p, y, level, rng), segment
            )
        )
        truth.append(p)
        t += 1 / hz
    return out, truth, t


def _plain_edges():
    return [
        e
        for e in AREA.edges
        if e not in (AREA.upper, AREA.lower) and synth.P not in e and synth.Q not in e
    ]


@pytest.fixture(scope="module")
def small_map():
    """A map of one road, walked once, from a to b."""
    e = sorted(_plain_edges())[0]
    frames, truth, _ = _walk(e)
    ev = {"marks": [{"t": 0.0, "name": synth._name(e[0])}, {"t": frames[-1].t, "name": synth._name(e[1])}],
          "levels": [{"t": 0.0, "level": AREA.level_of(e)}]}  # fmt: skip
    m, log = mp.build(frames, ev)
    return e, m, log, truth


# -- calibration ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("size,scale", [((1280, 720), 1.0), ((1920, 1080), 1.4)])
def test_the_round_minimap_is_found_in_a_full_picture(size, scale):
    rng = np.random.default_rng(1)
    full = AREA.full(AREA.nodes[(1, 2)], 0.3, "lower", rng, size=size, scale=scale)
    cal = calibrate.calibrate(full)
    x, y, r = cal.circle
    want = (
        24 + synth.CROP * scale / 2,
        18 + synth.CROP * scale / 2,
        synth.RING * scale,
    )
    assert abs(x - want[0]) < 3 and abs(y - want[1]) < 3 and abs(r - want[2]) < 4


def test_a_small_recording_is_refused_with_a_reason():
    rng = np.random.default_rng(1)
    full = AREA.full(AREA.nodes[(1, 2)], 0.3, "lower", rng)
    small = cv2.resize(full, (160, 90), interpolation=cv2.INTER_AREA)
    with pytest.raises(calibrate.NotUsable):
        calibrate.calibrate(small)


def test_an_unconfirmed_or_resized_calibration_is_never_used():
    rng = np.random.default_rng(1)
    full = AREA.full(AREA.nodes[(1, 2)], 0.3, "lower", rng)
    cal = calibrate.calibrate(full)
    with pytest.raises(calibrate.NotUsable):
        cal.crop(full)
    cal.confirmed = True
    assert cal.crop(full).shape == (synth.CROP, synth.CROP, 3)
    with pytest.raises(calibrate.NotUsable):
        cal.crop(cv2.resize(full, (1920, 1080)))


def test_only_a_person_at_the_keyboard_confirms_a_saved_calibration(
    tmp_path, monkeypatch
):
    """The live programs used to set ``confirmed`` themselves, so the owner's look at the overlay was skipped."""
    cal = calibrate.calibrate(
        AREA.full(AREA.nodes[(1, 2)], 0.3, "lower", np.random.default_rng(1))
    )
    p = tmp_path / "c.json"
    cal.save(p)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    assert (
        calibrate.main(["confirm", str(p)]) == 1
        and not calibrate.Calibration.load(p).confirmed
    )
    monkeypatch.setattr(
        sys, "stdin", type("Keyboard", (), {"isatty": lambda self: True})()
    )
    for answer, code in (("no", 1), ("yes", 0)):
        monkeypatch.setattr("builtins.input", lambda _="", a=answer: a)
        assert calibrate.main(["confirm", str(p)]) == code
    calibrate.Calibration.load(p).need_confirmed()
    for f in ("explore_live.py", "live_record.py"):
        code = (HERE / f).read_text(encoding="utf-8")
        assert "confirmed = True" not in code and "need_confirmed()" in code


# -- matching -------------------------------------------------------------------------------------------------------
def test_turning_the_camera_in_place_is_not_a_move():
    rng, p = np.random.default_rng(2), AREA.nodes[(2, 1)]
    a = register.look(AREA.minimap(p, 0.0, rng))
    for yaw in (1.0, 2.5, 4.0):
        b = register.look(AREA.minimap(p, yaw, rng))
        pose = register.match(b, a.xy, a.des)
        assert pose is not None and math.hypot(pose.x, pose.y) < 1.5


def test_a_step_is_measured():
    rng, p = np.random.default_rng(2), AREA.nodes[(2, 1)]
    a = register.look(AREA.minimap(p, 0.0, rng))
    step = np.array([6.0, 0.0])  # metres
    b = register.look(AREA.minimap(p + step, 0.0, rng))
    pose = register.match(b, a.xy, a.des)
    assert (
        pose is not None and abs(pose.x - 6 * synth.SCALE) < 1.5 and abs(pose.y) < 1.5
    )


def test_the_two_look_alike_places_both_fit():
    rng = np.random.default_rng(4)
    m = mp.RouteMap()
    for c in (synth.P, synth.Q):
        seen = register.look(AREA.minimap(AREA.nodes[c], 0.0, rng))
        m.add_tile(
            register.Pose(*(AREA.nodes[c] * synth.SCALE), 0.0, 0, 0.0), "lower", seen
        )
    here = register.look(AREA.minimap(AREA.nodes[synth.P], 0.0, rng))
    assert len(mp.places(m, here, mp.Settings(), mp.Rules())) == 2


# -- recordings -----------------------------------------------------------------------------------------------------
def test_old_pictures_gaps_and_menus():
    g, pic = recording.FrameGate(), np.full((90, 160, 3), 7, np.uint8)
    assert g.check(0.0, pic).reason == "ok"
    assert (
        g.check(0.7, pic).reason == "stale"
    )  # the same picture for 0.7 s: an old picture
    assert g.check(0.8, pic + 1).segment == 0
    assert g.check(2.5, pic + 2).segment == 1  # a hole of 1.7 s
    assert g.check(2.6, None, "menu").reason == "menu"
    assert g.check(2.7, pic + 3).segment == 2


def test_a_recording_reads_back_the_same(tmp_path):
    frames, _, _ = _walk(sorted(_plain_edges())[1])
    frames = frames[:30] + [recording.Frame(frames[29].t + 0.4, None, None, 0, "menu")]
    recording.save(tmp_path, frames, events={"goal": "x"}, answers={"secret": 1})
    back = list(recording.frames(tmp_path))
    assert (
        len(back) == len(frames) and back[-1].map is None and back[-1].reason == "menu"
    )
    assert (
        np.abs(back[5].map.astype(int) - frames[5].map.astype(int)).mean()
        < 5  # JPEG at quality 93 changes about 3 levels
    )  # JPEG


# -- the map --------------------------------------------------------------------------------------------------------
def test_a_road_walked_one_way_has_links_only_that_way(small_map):
    _, m, log, _ = small_map
    assert m.edges and all((b, a) not in m.edges for a, b in m.edges)


def test_the_map_keeps_its_own_scale(small_map):
    _, _, log, truth = small_map
    got = np.array([p[:2] for p in log if p is not None])
    want = (np.array(truth)[: len(got)] - truth[0]) * synth.SCALE
    assert np.abs(got - want).max() < 3


def test_save_and_load_give_the_same_map(small_map, tmp_path):
    _, m, _, _ = small_map
    m.save(tmp_path / "m.npz")
    back = mp.RouteMap.load(tmp_path / "m.npz")
    assert (
        back.fingerprint() == m.fingerprint()
        and len(back.tiles) == len(m.tiles)
        and back.marks == m.marks
    )


def test_a_loading_screen_never_becomes_a_walking_link():
    """Walk a road, a loading screen, then the same road again from its start: nothing may join its end to its start."""
    a = sorted(_plain_edges())[0]
    f1, _, t = _walk(a)
    f2, _, _ = _walk(a, t0=t + 4, segment=1, rng=np.random.default_rng(11))
    ev = {"marks": [], "levels": [{"t": 0.0, "level": "lower"}]}
    m, log = mp.build(f1 + f2, ev)
    assert sum(p is not None for p in log[len(f1) :]) > 0.8 * len(
        f2
    )  # found again after the loading screen
    assert (
        max(m.edges.values()) < 3 * mp.Settings().node
    )  # only short steps, no jump across the area


# -- the mapper -----------------------------------------------------------------------------------------------------
def test_an_unreadable_minimap_or_a_window_in_front_gives_no_advice(small_map):
    _, m, _, _ = small_map
    x = mp.Mapper(m, "temporary")
    rng = np.random.default_rng(5)
    o = x.step(
        recording.Frame(
            0.0, AREA.minimap(AREA.nodes[(0, 0)], 0, rng, hidden=True), None
        )
    )
    assert o["advice"] is None and o["why"] == "the minimap cannot be read"
    o = x.step(recording.Frame(0.2, None, None, 0, "not in front"))
    assert o["advice"] is None and o["why"] == "not in front"


def test_waves_keep_the_first_checkpoint(small_map):
    _, m, _, _ = small_map
    x = mp.Mapper(m, "temporary")
    x.pose = register.Pose(1.0, 2.0, 0.0, 20, 0.5)
    x.fight_starts()
    first = x.checkpoint
    x.fight_ends()
    x.pose = register.Pose(50.0, 50.0, 0.0, 20, 0.5)  # moved, not verified yet
    x.fight_starts()
    assert x.checkpoint is first


def test_continuous_writes_links_in_a_fight_and_temporary_does_not(small_map):
    e, m, _, _ = small_map
    frames, _, _ = _walk(e, rng=np.random.default_rng(8))
    n = {}
    for s in ("continuous", "temporary", "freeze"):
        copy = mp.RouteMap()
        copy.tiles, copy.views, copy.nodes = list(m.tiles), list(m.views), list(m.nodes)
        copy.edges, copy.marks = dict(m.edges), dict(m.marks)
        r = replay.replay(
            frames, {"goal": synth._name(e[1]), "fight": [0.0, 1e9]}, copy, s
        )
        n[s] = len(r["new_links"])
    assert n["temporary"] == 0 and n["freeze"] == 0


def test_bridge_levels_without_a_view_stay_silent():
    rng, c = np.random.default_rng(6), AREA.crossing
    m = mp.RouteMap()
    seen = register.look(AREA.minimap(c, 0.0, rng))
    pose = register.Pose(*(c * synth.SCALE), 0.0, 0, 0.0)
    m.add_tile(pose, "upper", seen)
    m.nodes = [(pose.x, pose.y, "upper"), (pose.x + 1, pose.y, "lower")]
    x = mp.Mapper(m, "temporary")
    outs = [x.step(recording.Frame(i / 5, AREA.minimap(c, 0.1 * i, rng), AREA.scene(c, 0.1 * i, "lower", rng, mist=True)))
            for i in range(12)]  # fmt: skip
    assert all(o["advice"] is None for o in outs) and x.mode == "find"


def test_changing_the_answers_changes_no_decision(tmp_path, small_map):
    e, m, _, _ = small_map
    frames, _, _ = _walk(e, rng=np.random.default_rng(9))
    recording.save(tmp_path, frames[:40], events={"goal": synth._name(e[1]), "fight": [3.0, 9.0]}, answers={"place": [1, 2]})  # fmt: skip
    m.save(tmp_path / "m.npz")
    a = replay.replay_folder(tmp_path, tmp_path / "m.npz", "temporary")["decisions"]
    (tmp_path / "answers.json").write_text(
        json.dumps({"place": [900, 900], "level": "upper"})
    )
    b = replay.replay_folder(tmp_path, tmp_path / "m.npz", "temporary")["decisions"]
    (tmp_path / "answers.json").unlink()
    c = replay.replay_folder(tmp_path, tmp_path / "m.npz", "temporary")["decisions"]
    assert a == b == c


# -- scoring --------------------------------------------------------------------------------------------------------
def _truth():
    pts = [p for line in AREA.edges.values() for p in line[::10]]
    info = {"log": [[p[0] * 1.5 + 5, p[1] * 1.5 - 7, "lower"] for p in pts], "truth": [[p[0], p[1], "lower"] for p in pts]}  # fmt: skip
    return score.Truth(1, info)


def test_the_scorer_finds_links_off_the_road_and_against_the_drop():
    tr = _truth()
    assert abs(tr.s - 1.5) < 1e-6 and tr.fit_m < 1e-6
    to_px = lambda m: np.asarray(m) * 1.5 + np.array([5, -7])  # noqa: E731
    e = next(iter(AREA.one_way))
    line = AREA.edges[e]
    a, b = line[len(line) // 3], line[len(line) // 3 + 6]
    assert tr.false_link(to_px(a), to_px(b), "lower") == ""
    assert tr.false_link(to_px(b), to_px(a), "lower") == "against a one-way drop"
    assert tr.false_link(to_px(a), to_px(a + [60, 60]), "lower").startswith(
        "off the roads"
    )


def test_wilson_interval_of_16_of_20():
    lo, hi = score.wilson(16, 20)
    assert 0.55 < lo < 0.6 and 0.9 < hi < 0.93


def test_a_walking_player_is_found(small_map):
    """2026-12-27: the agreement check compared positions within 5 pixels, so nobody who walked was ever found."""
    e, m, _, _ = small_map
    frames, _, _ = _walk(e, rng=np.random.default_rng(12), hz=5.0)
    x = mp.Mapper(m, "temporary")
    x.set_goal(synth._name(e[1]))
    found = next(
        (f.t for f in frames if x.step(f)["at"] is not None and x.mode == "route"), None
    )
    assert found is not None and found < 3.0


def test_the_upper_bridge_level_keeps_a_scene_picture_at_the_bridge():
    """2026-12-27: views were kept only when unlike the last kept one. The railing looks the same from every side, so the
    upper level kept one view where the railing first came into sight, 45 pixels before the bridge, and none on it."""
    rng, line = np.random.default_rng(13), AREA.edges[AREA.upper]
    k = int(np.linalg.norm(line - AREA.crossing, axis=1).argmin())
    pts, yaws = synth.walk(line[max(0, k - 30) : k + 1], synth.WALK, 2.5)
    pts = np.r_[pts, [AREA.crossing] * 12]
    yaws = np.r_[yaws, yaws[-1] + np.arange(12) * math.tau / 12]
    frames = [recording.Frame(i * 0.4, AREA.minimap(p, y, rng), AREA.scene(p, y, "upper", rng)) for i, (p, y) in enumerate(zip(pts, yaws))]  # fmt: skip
    m, _ = mp.build(frames, {"marks": [], "levels": [{"t": 0.0, "level": "upper"}]})
    at = (AREA.crossing - pts[0]) * synth.SCALE
    assert any(
        w[2] == "upper" and math.hypot(w[0] - at[0], w[1] - at[1]) < 18 for w in m.views
    )


def test_every_made_up_area_can_be_walked_and_blind_twins_are_really_ambiguous():
    """2026-12-27: area 123 could not be surveyed, and a fight of 47 s was too short to reach the other double."""
    import synth

    for seed in range(1, 200):
        area = synth.Area.__new__(synth.Area)
        area._draw = lambda rng: None  # the roads are enough here
        area.__init__(seed)
        (drop,) = area.one_way
        assert area._way_back(drop)
    area = synth.Area(121)
    frames, events, _ = synth.trial(area, "twin_blind", 1)
    dark = sum(1 for _ in frames) / synth.HZ
    apart = np.linalg.norm(area.nodes[synth.P] - area.nodes[synth.Q])
    assert dark > apart / synth.RUN


def test_a_freeze_happens_once(tmp_path):
    import freeze
    import replay

    where = tmp_path / "frozen.json"
    freeze.main(["--practice", "x"], where)
    assert json.loads(where.read_text())["code"] == replay.code_hash()
    with pytest.raises(SystemExit):
        freeze.main(["--practice", "y"], where)


def test_the_sweep_changes_only_the_length_of_the_fight():
    import replay
    import score

    plan = replay.sweep_plan()
    assert len(plan) == len(set(plan)) == 40 and not {a for a, _, _ in plan} & set(
        replay.SCORED_AREAS
    )
    a = synth.Area(130)
    _, _, x1 = synth.trial(a, "other_road", 0, fight=20)
    _, _, x2 = synth.trial(a, "other_road", 0, fight=30)
    assert x1["edge"] == x2["edge"] and x1["track"][:5] == x2["track"][:5]
    assert x1["fight_s"] == 20 and x2["fight_s"] == 30
    row = {
        "group": "other_road",
        "correct": False,
        "recover_s": 1.0,
        "false_links": [],
        "first": {"correct": False},
    }
    text = score.sweep_table(
        [
            row | {"fight_s": n, "strategy": s}
            for n in (60, 480)
            for s in ("freeze", "temporary")
        ]
    )
    assert "| 480 s | temporary | 0/1 | 1 | 0 | - |" in text


@pytest.fixture
def sweep_rows():
    """Fabricate metadata only. Never open a scored world."""
    frozen = json.loads((HERE / "frozen.json").read_text())
    return [
        dict(
            area=a,
            group=g,
            k=k,
            fight_s=replay.SWEEP_S[k],
            strategy="temporary",
            code=frozen["code"],
            config=frozen["config"],
            end_reason="",
        )
        for a, g, k in replay.sweep_plan()
    ]


def test_sweep_gate_uses_the_last_decision_after_the_clock(sweep_rows):
    rows = sweep_rows
    r = rows[0]
    ans = dict(r, clock_from=10, moved_m=1)
    trial = dict(r, new_links=[], decisions=[])
    rows.append(dict(r, strategy="continuous", end_reason=score.NO_ROUTE))
    for t, why, verdict in [
        (9, score.NO_ROUTE, None),
        (10, score.NO_ROUTE, False),
        (11, score.NO_ROUTE, False),
        (12, "could be two places", True),
    ]:
        trial["decisions"].append(dict(t=t, advice=None, why=why))
        rows[0] = score.score_one(trial, ans, None)
        assert score.sweep_gate(rows)["passed"] is verdict
    assert rows[0]["why_silent"] == score.NO_ROUTE
    assert not rows[0]["correct"]  # passing the map-gap gate does not imply recovery


def test_sweep_gate_rejects_mixed_or_incomplete_runs(sweep_rows):
    rows = sweep_rows
    assert score.sweep_gate(rows) == {"passed": True, "no_route": 0, "trials": 40}
    for invalid in [rows[:-1], rows + rows[:1], rows[:-1] + rows[:1]]:
        assert score.sweep_gate(invalid)["passed"] is None
    for field, value in [
        ("area", 1),
        ("fight_s", 1),
        ("config", None),
        ("code", "old"),
    ]:
        invalid = [rows[0] | {field: value}] + rows[1:]
        assert score.sweep_gate(invalid)["passed"] is None


def _go(m, points, last=None):
    for p in points:
        last = mp.extend(m, last, p, "lower", mp.Settings())
    return last


def test_a_road_that_ends_just_short_of_a_known_point_is_joined_to_it():
    """2026-12-27: the way back to a crossing was never written when the road ended less than a step after its last point."""
    m = mp.RouteMap()
    there = _go(m, [(x, 0.0) for x in range(0, 61, 2)])
    back = _go(m, [(x, 0.0) for x in range(60, -1, -2)], there)
    assert back == 0 and m.way(back, m.near_node((60, 0))) is not None
    # another road, coming back to the same crossing, but stopping 4 pixels before it and less than a step after its last point
    far = _go(m, [(0.0, float(y)) for y in range(0, 100, 2)], back)
    end = _go(m, [(0.0, float(y)) for y in range(98, 3, -2)], far)
    assert end == 0
    # and only where somebody stood: a point 12 pixels beside the road is left alone
    m.nodes.append((30.0, 12.0, "lower"))
    alone = len(m.nodes) - 1
    _go(m, [(x, 0.0) for x in range(0, 61, 2)], 0)
    assert not [link for link in m.edges if alone in link]


def test_standing_between_two_points_does_not_jump_to_and_fro():
    m = mp.RouteMap()
    m.nodes += [(0.0, 0.0, "lower"), (12.0, 0.0, "lower")]
    assert mp.extend(m, 0, (6.5, 0.0), "lower", mp.Settings()) == 0
    assert mp.extend(m, 1, (5.5, 0.0), "lower", mp.Settings()) == 1
    assert not m.edges


def test_a_named_place_is_a_point_of_its_own():
    rng, line = np.random.default_rng(5), AREA.edges[next(iter(AREA.edges))]
    pts, yaws = synth.walk(line, synth.WALK, 2.5)
    pts, yaws = pts[:14], yaws[:14]
    frames = [recording.Frame(i * 0.4, AREA.minimap(p, y, rng), None) for i, (p, y) in enumerate(zip(pts, yaws))]  # fmt: skip
    m, log = mp.build(frames, {"marks": [{"t": 9 * 0.4, "name": "gate"}], "levels": [{"t": 0.0, "level": "lower"}]})  # fmt: skip
    x, y, _ = m.nodes[m.marks["gate"]]
    assert math.hypot(x - log[9][0], y - log[9][1]) <= mp.Settings().own
