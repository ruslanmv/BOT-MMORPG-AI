"""The explorer's way out of rocks: towards the nearest road on the minimap, never back towards the rock."""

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
import explore_live as e  # noqa: E402
import memory  # noqa: E402


def _crop():
    """Olive land, a beige road 30 pixels east of the player, water 40 pixels to the west."""
    im = np.full((192, 192, 3), (40, 110, 100), np.uint8)  # BGR olive
    cv2.line(im, (126, 20), (126, 170), (150, 185, 200), 6)  # beige road
    cv2.rectangle(im, (20, 40), (56, 150), (170, 120, 40), -1)  # blue water
    return im


def test_the_nearest_road_is_found_and_the_rock_way_is_avoided():
    assert abs(e.road_way(_crop()) - 90) <= 10
    other = e.road_way(_crop(), avoid=[90])
    assert other is not None and abs((other - 90 + 180) % 360 - 180) > 40


def test_no_road_in_sight():
    assert e.road_way(np.full((192, 192, 3), (40, 110, 100), np.uint8)) is None


def test_road_and_water_colours():
    road, water = e.colours(_crop())
    assert road[96, 126] and water[96, 38] and not road[96, 96] and not water[96, 96]


def test_the_far_target_is_the_road_furthest_from_where_we_have_been():
    im = np.full((192, 192, 3), (40, 110, 100), np.uint8)
    cv2.line(
        im, (96, 5), (96, 187), (150, 185, 200), 6
    )  # a road from north to south through the player
    north_visited = [(0, -40), (0, -20), (0, 0)]
    t = e.frontier(im, (0, 0), north_visited)
    assert t is not None and t[1] > 40  # it heads south, where nobody has been
    # without any road a land target is still found (2026-12-27: it used to give none and the explorer swung about)
    assert (
        e.frontier(np.full((192, 192, 3), (40, 110, 100), np.uint8), (0, 0), [(0, 0)])
        is not None
    )


def test_a_road_due_north_is_a_valid_way_out():
    """2026-12-27: ``road_way(...) or back`` treated 0 degrees (north) as no road and walked straight back instead."""
    im = np.full((192, 192, 3), (40, 110, 100), np.uint8)
    cv2.line(
        im, (40, 66), (152, 66), (150, 185, 200), 5
    )  # a road 30 pixels north of the player
    assert e.road_way(im) == 0 and e.escape_way(im, [180]) == 0


def test_leaving_a_rock_keeps_the_way_walked():
    """2026-12-27: after leaving a rock the place was reset to where the climb began; now it is found from the picture."""
    import memory
    import register as rg
    import synth

    area, rng = synth.Area(1), np.random.default_rng(1)
    p0 = area.nodes[(2, 1)]
    loc = memory.Localizer(rg.look(area.minimap(p0, 0.0, rng)))
    at = loc.locate(
        rg.look(area.minimap(p0 + [4.0, 0.0], 0.0, rng))
    )  # walked 4 m east while leaving
    assert at is not None and abs(at[0] - 4 * synth.SCALE) < 1.5 and abs(at[1]) < 1.5
    back = loc.locate(
        rg.look(area.minimap(p0 + [0.5, 0.0], 0.0, rng))
    )  # back near the start: found against the old key
    assert back is not None and abs(back[0] - 0.5 * synth.SCALE) < 1.5


def test_coverage_counts_new_squares_and_repeats():
    import memory

    cov = memory.Coverage(cell=8)
    assert cov.walk((0, 0), (40, 0)) == 6 and cov.walk((40, 0), (0, 0)) == 0
    s = memory.summary([(0, 0), (40, 0), (0, 0)], cov, 1.0, [True, False], [5.0, 7.0])
    assert (
        s["new_squares"] == 6
        and s["farthest_px"] == 40
        and s["repeat_share"] == 0.5
        and s["recoveries_located_again"] == 1
    )


def test_going_in_circles_is_noticed():
    import memory

    lp = memory.Loops(window=4)
    assert not any(lp.add(n) for n in (3, 0, 0, 2, 0))
    assert [lp.add(0) for _ in range(3)][-1]


def test_the_memory_survives_a_restart(tmp_path):
    import memory
    import register as rg
    import synth

    area, rng = synth.Area(1), np.random.default_rng(2)
    p0 = area.nodes[(2, 1)]
    loc = memory.Localizer(rg.look(area.minimap(p0, 0.0, rng)), at=(100.0, 50.0))
    loc.save(tmp_path / "m.npz")
    back = memory.Localizer.load(tmp_path / "m.npz")
    at = back.locate(rg.look(area.minimap(p0 + [2.0, 0.0], 0.0, rng)))
    assert at is not None and abs(at[0] - (100 + 2 * synth.SCALE)) < 1.5
    memory.save_state(
        tmp_path / "m.json", [np.zeros(2), np.ones(2)], [(np.zeros(2), 45.0)]
    )
    v, w = memory.load_state(tmp_path / "m.json")
    assert len(v) == 2 and w[0][1] == 45.0


def test_water_ways_are_never_chosen():
    import detect
    import memory

    im = _crop()
    cv2.rectangle(
        im, (50, 60), (84, 132), (170, 120, 40), -1
    )  # water right next to the player, to the west
    # the aim points at the water
    best = e.choose(im, (0, 0), memory.Coverage(), 0, None, 270, {}, detect.Blocked())
    assert best is not None and best[1] != 270


def test_the_script_really_starts():
    """2026-12-27: a rewrite dropped the lines that call main(); the explorer then did nothing and said nothing."""
    import subprocess

    f = (
        Path(__file__).resolve().parents[1]
        / "devtools"
        / "outdoor_map"
        / "explore_live.py"
    )
    r = subprocess.run(
        [sys.executable, str(f), "--help"], capture_output=True, text=True, timeout=60
    )
    assert r.returncode == 0 and "--calibration" in r.stdout and "--memory" in r.stdout


def test_the_view_cone_and_the_sky_are_not_road():
    """2026-12-27: the camera's light view cone and the sky around the minimap were taken for road."""
    land = (30, 112, 100)  # BGR of Genshin's olive land: hue about 36
    cone = (
        60,
        150,
        140,
    )  # the same land lightened by the view cone: hue still about 36
    road = (110, 160, 160)  # the beige road: hue about 30
    im = np.full((192, 192, 3), land, np.uint8)
    cv2.ellipse(im, (96, 96), (70, 70), 0, -30, 30, cone, -1)
    cv2.line(im, (96, 96), (96, 20), road, 5)
    im[:6] = (230, 220, 210)  # pale sky above the disc
    r, _ = e.colours(im)
    assert r[60, 96] and not r[96, 150] and not r[2, 96]


def test_the_players_arrow_is_not_water():
    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    cv2.fillPoly(
        im, [np.array([[96, 80], [86, 106], [106, 106]])], (230, 200, 40)
    )  # the cyan arrow
    _, w = e.colours(im)
    assert not w.any()


def test_long_steps_only_with_no_water_in_sight():
    assert e.step_seconds(1.5, 0.0, 0.0, False) == 4.0
    assert (
        e.step_seconds(1.5, 0.6, 0.2, False) == 1.5
        and e.step_seconds(1.5, 0.6, 0.0, True) == 1.5
    )


def test_a_target_beyond_water_is_never_chosen_and_land_is_used_without_a_road():
    """2026-12-27: road pixels alone gave a target beyond a lake, and no target where no road reached the edge."""
    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)  # land, no road at all
    cv2.rectangle(im, (0, 0), (70, 192), (170, 120, 40), -1)  # a lake on the west
    t = e.frontier(
        im, (0, 0), [(0, 0), (30, 0)]
    )  # been at the start and 30 pixels east
    assert t is not None and t[0] > -26  # never across the lake on the west
    assert (
        e.frontier(im, (0, 0), [(0, 0)], avoid=[t]) is not None
    )  # a given-up target is avoided, another is found


def _guard(monkeypatch, hp, hud, crop, ref="walking keys"):
    monkeypatch.setattr(e, "health", lambda full, cal: next(hp))
    monkeypatch.setattr(e, "normal", lambda full, ref: next(hud))
    cal = type("Cal", (), {"crop": lambda self, full: crop})()
    return e.Guard(None, cal, 90, ref, 1.0)


def test_the_walk_ends_at_once_near_water_and_after_two_pictures_of_trouble(
    monkeypatch,
):
    land = np.full((192, 192, 3), (40, 110, 100), np.uint8)
    g = _guard(monkeypatch, iter([1.0, 0.8, 1.0, 0.8, 0.8]), iter([1.0] * 9), land)
    assert [g.judge(None) for _ in range(5)] == ["", "", "", "", "health went down"]
    g = _guard(monkeypatch, iter([1.0] * 9), iter([0.9, 0.3, 0.3]), land)
    assert [g.judge(None) for _ in range(3)] == ["", "", "not walking any more"]
    lake = land.copy()
    cv2.rectangle(
        lake, (108, 60), (180, 130), (170, 120, 40), -1
    )  # to the east, where it walks
    assert (
        _guard(monkeypatch, iter([1.0]), iter([1.0]), lake).judge(None)
        == "water close by"
    )


def test_leaving_a_rock_is_watched_for_water_and_health_but_not_for_the_walking_keys(
    monkeypatch,
):
    land = np.full((192, 192, 3), (40, 110, 100), np.uint8)
    g = _guard(monkeypatch, iter([1.0, 1.0, 0.8, 0.8]), iter([]), land, ref=None)
    assert [g.judge(None) for _ in range(4)] == ["", "", "", "health went down"]


def test_every_walk_of_the_explorer_is_watched():
    """2026-12-27: two short walks (a step back, leaving a rock) had no check while the keys were held."""
    import ast

    calls = [
        c
        for c in ast.walk(ast.parse(Path(e.__file__).read_text(encoding="utf-8")))
        if isinstance(c, ast.Call)
        and getattr(c.func, "id", "") == "send"
        and getattr(c.args[0], "value", "") == "hold"
    ]
    assert len(calls) >= 3
    assert all("watch" in {k.arg for k in c.keywords} for c in calls)


def test_the_continuous_explorer_starts_and_turns_compass_ways_into_keys():
    import subprocess

    import drive_explore as de

    assert (
        de.keys_for(90, 90) == "w"
        and de.keys_for(0, 90) == "a"
        and de.keys_for(180, 0) == "s"
    )
    f = (
        Path(__file__).resolve().parents[1]
        / "devtools"
        / "outdoor_map"
        / "drive_explore.py"
    )
    r = subprocess.run(
        [sys.executable, str(f), "--help"], capture_output=True, text=True, timeout=60
    )
    assert r.returncode == 0 and "--seconds" in r.stdout
    assert de.DRIVE_S <= 1.5  # never longer than the helper allows


def test_an_error_during_a_run_still_saves_the_memory_and_the_summary(
    tmp_path, monkeypatch
):
    """2026-12-27: a crash at the end of a run lost its summary and its memory."""
    import types

    import calibrate
    import drive_explore as de
    import synth

    area, rng = synth.Area(1), np.random.default_rng(3)
    full = area.full(area.nodes[(2, 1)], 0.0, "lower", rng)
    # Give the synthetic scene a visible skill icon so the helper failure
    # happens during movement, after the startup screen check.
    cv2.circle(full, (1160, 666), 18, (245, 245, 245), -1)
    cal = calibrate.Calibration(
        "t",
        (full.shape[1], full.shape[0]),
        (24 + 96, 18 + 96, 90.0),
        238.0,
        confirmed=True,
    )

    class Stream:
        def latest(self, fresh=True):
            return full

    def send(action, **kw):
        if action == "drive" and kw.get("keys"):
            raise RuntimeError("the helper went away")
        return {"ok": True}

    monkeypatch.setattr(de.ex, "health", lambda full, cal: 1.0)
    a = types.SimpleNamespace(seconds=5, out=tmp_path, memory=str(tmp_path / "mem"))
    r = de.run(a, cal, send, Stream())
    assert (
        r["stopped"].startswith("error: RuntimeError")
        and (tmp_path / "mem.npz").exists()
        and (tmp_path / "mem.json").exists()
    )


def test_when_everything_in_sight_is_known_the_target_lies_far_beyond():
    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    seen = [
        (x, y) for x in range(-80, 81, 10) for y in range(-80, 81, 10) if x <= 40
    ]  # all known but the far east
    t = e.frontier(im, (0, 0), seen)
    assert t is not None and np.hypot(*t) > 150 and t[0] > 100  # far out, to the east
    again = e.frontier(
        im, (0, 0), seen, avoid=[t]
    )  # given up: not the same one at once
    assert again is None or np.hypot(*(again - t)) > 40


def test_boxed_in_means_the_far_way_even_when_something_near_is_new():
    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    t_near = e.frontier(im, (0, 0), [(0, 0)])
    t_far = e.frontier(im, (0, 0), [(0, 0)], far_first=True)
    assert np.hypot(*t_near) < 90 and np.hypot(*t_far) > 150


def test_boxed_in_the_road_wins_over_open_land():
    import detect
    import memory

    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    cv2.line(im, (96, 96), (96, 10), (110, 160, 160), 6)  # a road to the north
    cov = memory.Coverage()
    for x in range(-40, 41, 8):  # everything near is known
        for y in range(-40, 41, 8):
            cov.cells.add((x // 8, y // 8))
    best = e.choose(
        im, (0, 0), cov, 0, None, 90, {}, detect.Blocked(), boxed=True
    )  # the far aim is east
    assert best[1] == 0  # boxed in, the road north wins


def test_boxed_in_a_known_wall_still_wins_over_the_road():
    import detect
    import memory

    im = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    cv2.line(
        im, (96, 96), (96, 10), (110, 160, 160), 6
    )  # a road to the north, where the far aim is too
    cov, walls = memory.Coverage(), detect.Blocked()
    cov.cells |= {
        (x // 8, y // 8) for x in range(-40, 41, 8) for y in range(-40, 41, 8)
    }
    assert e.choose(im, (0, 0), cov, 0, None, 0, {}, walls, boxed=True)[1] == 0
    walls.walls.append((np.zeros(2), 0))  # but north is a wall
    assert e.choose(im, (0, 0), cov, 0, None, 0, {}, walls, boxed=True)[1] not in (
        0,
        45,
        315,
    )


def test_a_route_out_follows_the_old_trail_to_the_edge_of_the_known():
    import memory

    trail = [(x, 0.0) for x in range(0, 121, 3)] + [
        (120.0, y) for y in range(3, 61, 3)
    ]  # east, then south
    cov = memory.Coverage()
    for a, b in zip(trail, trail[1:]):
        cov.walk(a, b)
    for x in range(-40, 50, 8):  # the start area is known all around
        for y in range(-40, 40, 8):
            cov.cells.add((x // 8, y // 8))
    r = memory.Trails(trail).route((2, 1), memory.edge_score(cov))
    assert (
        r and np.linalg.norm(r[-1] - np.array([120, 60])) < 20
    )  # the far end of the trail, at the edge of the known
    assert all(
        np.linalg.norm(np.array(p) - np.array(q)) < 21 for p, q in zip(r, r[1:])
    )  # only steps along the trail


def test_no_target_is_infinitely_far():
    import drive_explore as de

    assert de.away(None, (0, 0)) == float("inf") and de.away((3, 4), (0, 0)) == 5.0


def test_a_route_that_does_not_get_on_is_given_up_and_goes_around_next_time():
    import memory

    # two trails from the start to the far east: a short one and a longer one in the south
    short = [(x, 0.0) for x in range(0, 121, 5)]
    south = (
        [(0.0, y) for y in range(0, 41, 5)]
        + [(x, 40.0) for x in range(5, 121, 5)]
        + [(120.0, y) for y in range(35, -1, -5)]
    )
    cov = memory.Coverage()
    cov.cells |= {(x, y) for x in range(-6, 12) for y in range(-6, 10)}
    out = memory.WayOut()
    trail = short + short[::-1] + south
    assert out.begin(0.0, (0, 0), trail, cov) and out.target(1.0, (0, 0)) is not None
    assert (
        out.target(14.0, (0, 0)) is not None and out.target(17.0, (0, 0)) is None
    )  # pushing against something
    assert not out.active and out.failed
    assert not out.begin(20.0, (0, 0), trail, cov)  # not again at once
    assert out.begin(50.0, (0, 0), trail, cov)
    assert all(np.linalg.norm(p - f) > 8 for p in out.points for f in out.failed)


def test_cutting_a_corner_does_not_leave_a_point_behind():
    import memory

    out = memory.WayOut()
    out.points, out.since = [np.array(p, float) for p in ((0, 12), (0, 24), (12, 24), (24, 24), (36, 24))], 0.0  # fmt: skip
    # straight to the third point, 12 px past the first; before, she stood here until the way was given up after 15 s
    assert np.allclose(out.target(5.0, (12, 24)), (36, 24)) and out.since == 5.0
    assert out.target(16.0, (24, 24)) is not None and not out.failed


def test_a_route_ends_at_its_last_point():
    import memory

    out = memory.WayOut()
    out.points, out.since = [np.array([10.0, 0]), np.array([20.0, 0])], 0.0
    assert np.allclose(out.target(1.0, (0, 0)), (20, 0))
    assert (
        out.target(5.0, (19, 0)) is None
        and not out.active
        and out.arrived == 1
        and not out.failed
    )


def test_a_bar_that_is_not_seen_is_unknown_health_not_zero():
    import calibrate

    cal = calibrate.Calibration("t", (1280, 720), (113, 82, 67), 100.0, confirmed=True, status={"health": [538 / 1280, 668 / 720, 742 / 1280, 677 / 720]})  # fmt: skip
    dark = np.full((720, 1280, 3), 20, np.uint8)
    assert e.health(dark, cal) is None
    cv2.rectangle(dark, (538, 669), (640, 676), (60, 230, 150), -1)
    assert 0.45 < e.health(dark, cal) < 0.55


def test_health_that_stays_unreadable_ends_the_walk(monkeypatch):
    """Wait out a flash, then stop if the bar stays hidden."""
    land = np.full((192, 192, 3), (40, 110, 100), np.uint8)
    g = _guard(monkeypatch, iter([1.0, None, 1.0, None, None]), iter([1.0] * 9), land)
    assert [g.judge(None) for _ in range(5)] == [""] * 4 + ["health cannot be read"]


def test_the_start_waits_a_moment_for_the_health_bar(monkeypatch):
    stream = type("Stream", (), {"latest": lambda self: None})()
    for seen, answer in (([None, None, 0.7], 0.7), ([None] * 6, None), ([0.9], 0.9)):
        left = iter(seen)
        monkeypatch.setattr(e, "health", lambda full, cal, left=left: next(left))
        assert e.first_health(stream, None, None, sleep=lambda s: None) == answer


def _road_crop():
    crop = np.full((192, 192, 3), (60, 120, 100), np.uint8)  # land
    road = (150, 190, 215)  # beige road (BGR), hue inside the road band
    cv2.line(
        crop, (110, 96), (110, 30), road, 4
    )  # a road just east of the arrow going north...
    cv2.line(crop, (110, 96), (60, 170), road, 4)  # ...and south-west
    return crop


def test_road_step_follows_the_road_to_its_unknown_end():
    crop = _road_crop()
    road, _ = e.colours(crop)
    assert road.sum() > 200  # the test road is seen as road
    pos = np.array([500.0, 500.0])
    south_known = [
        pos + (np.array([60, 170]) - 96) + d for d in ((0, 0), (5, 5), (-5, -5))
    ]
    way, tgt = e.road_step(crop, pos, [pos] + south_known)
    assert tgt[1] < pos[1] - 40  # the northern end, the unknown one
    off = way - pos
    assert (
        0 < off[0] < 16 and np.hypot(*off) < 16
    )  # first to the road, close by in the east


def test_road_step_gives_none_without_a_road_or_when_all_is_known():
    land = np.full((192, 192, 3), (60, 120, 100), np.uint8)
    assert e.road_step(land, (0.0, 0.0), [(0.0, 0.0)]) is None
    crop = _road_crop()
    pos = np.array([0.0, 0.0])
    everywhere = [(x, y) for x in range(-96, 97, 8) for y in range(-96, 97, 8)]
    assert e.road_step(crop, pos, everywhere) is None


def test_road_pixels_do_not_join_across_a_one_pixel_stream():
    crop = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    cv2.line(crop, (96, 96), (96, 20), (110, 160, 160), 5)
    pos = np.zeros(2)
    assert e.road_step(crop, pos, [pos]) is not None
    crop[66, :] = (170, 120, 40)
    assert e.road_step(crop, pos, [pos]) is None


def test_early_roads_only_join_nearby_dry_paths_without_turning_back():
    pos = np.zeros(2)
    crop = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    cv2.line(crop, (120, 96), (120, 22), (110, 160, 160), 4)
    assert e.early_road(crop, pos, [pos], [], None) == pytest.approx(90)
    assert e.early_road(crop, pos, [pos], [], 270) is None
    assert e.early_road(crop, pos, [pos], [(24, -65), (24, -42)], None) is None
    assert e.early_road(np.roll(crop, 18, axis=1), pos, [pos], [], None) is None
    crop[:, 115] = (170, 120, 40)
    assert e.early_road(crop, pos, [pos], [], None) is None


def test_early_road_hint_preserves_water_wall_enemy_and_blocked_way_checks():
    import detect

    land = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    pos, cov, walls = np.zeros(2), memory.Coverage(), detect.Blocked()

    def pick(hint=90, stuck=None, **kw):
        return e.choose(
            land, pos, cov, 0, None, None, stuck or {}, walls, road_hint=hint, **kw
        )[1]

    assert pick(None) == 0 and pick() == 90
    assert pick(room=lambda ways: [w for w in ways if w != 90]) != 90
    assert pick(stuck={90: 1.5}) != 90
    assert pick(doubt=[90]) != 90
    assert pick(boxed=True) == pick(None, boxed=True)
    walls.add(pos, 90)
    assert pick() != 90
    walls.walls.clear()
    land[80:112, 114:140] = (170, 120, 40)
    assert pick() != 90


def test_a_health_bar_that_jumps_up_by_itself_means_the_character_changed():
    assert e.switched_by_itself(
        0.703, 0.993
    )  # Keqing fell, Jean took over (2026-12-27)
    assert not e.switched_by_itself(0.70, 0.72)  # reading noise
    assert not e.switched_by_itself(0.70, None)  # bar not seen
    assert not e.switched_by_itself(None, 0.99)  # nothing known before


def test_a_red_low_health_bar_is_read_as_low_health_not_unknown():
    import calibrate

    cal = calibrate.Calibration("t", (1280, 720), (113, 82, 67), 100.0, confirmed=True, status={"health": [538 / 1280, 668 / 720, 742 / 1280, 677 / 720]})  # fmt: skip
    img = np.full((720, 1280, 3), 20, np.uint8)
    cv2.rectangle(
        img, (538, 669), (560, 676), (40, 40, 200), -1
    )  # BGR red, about a tenth
    hp = e.health(img, cal)
    assert hp is not None and hp < 0.2


def test_red_behind_the_bar_never_looks_like_more_health():
    box = np.full((10, 200, 3), 60, np.uint8)
    cal = types.SimpleNamespace(boxes=lambda _f: {"health": box})
    box[:, :80] = (60, 230, 150)
    box[:, 120:] = (40, 40, 220)  # a red flash behind the empty part
    assert e.health(None, cal) == 0.4
    box[:] = (40, 40, 220)  # the whole place is red: not a bar
    assert e.health(None, cal) is None
    box[:, :100] = 60  # red, but not from the left edge
    assert e.health(None, cal) is None


@pytest.mark.parametrize("colour", [(60, 60, 230), (60, 230, 150)])
def test_health_ignores_detached_marks_and_rejects_bad_crops(colour):
    import types

    cal = types.SimpleNamespace(boxes=lambda frame: {"health": frame})
    box = np.zeros((10, 200, 3), np.uint8)
    box[1, -1] = colour
    box[:, 150:155] = colour
    assert e.health(box, cal) is None
    box[:, :40] = colour
    assert e.health(box, cal) == 0.2
    assert e.health(box[:2], cal) is None


def test_digits_on_the_bar_do_not_shorten_it_and_a_split_bar_is_unknown():
    box = np.full((14, 306, 3), 30, np.uint8)
    cal = types.SimpleNamespace(boxes=lambda _f: {"health": box})
    box[:, :245] = (60, 230, 150)
    for x in range(
        110, 200, 15
    ):  # white strokes as high as the bar, 6 pixels with outline
        box[:, x : x + 6] = (250, 250, 250)
    assert e.health(None, cal) == round(245 / 306, 3)
    box[:, 110:150] = 30  # something wide in front: 36 percent would be a wrong number
    assert e.health(None, cal) is None


@pytest.mark.parametrize("width", [57, 97, 117, 157])
@pytest.mark.parametrize("gap", [30, 250])
def test_speck_after_a_short_gap_cannot_cross_a_health_threshold(width, gap):
    box = np.full((10, 200, 3), 30, np.uint8)
    colour = (60, 60, 230) if width < 60 else (60, 230, 150)
    box[:, :width] = colour
    box[:, width : width + 4] = gap
    box[1, width + 4] = colour
    cal = types.SimpleNamespace(boxes=lambda _f: {"health": box})
    assert e.health(None, cal) == width / 200


@pytest.mark.parametrize("end", [140, 200])
def test_a_long_white_digit_band_preserves_high_health(end):
    box = np.full((10, 200, 3), 30, np.uint8)
    box[:, :end] = (60, 230, 150)
    box[:, 66:128] = 250
    cal = types.SimpleNamespace(boxes=lambda _f: {"health": box})
    assert e.health(None, cal) == end / 200


def test_small_bar_with_printed_digits_at_the_heal_threshold():
    box = np.full((9, 204, 3), 45, np.uint8)
    box[:, :102] = (60, 230, 150)
    text, font, size = "9000/18000", cv2.FONT_HERSHEY_SIMPLEX, 9 / 22
    (w, h), _ = cv2.getTextSize(text, font, size, 1)
    at = ((204 - w) // 2, (9 + h) // 2)
    cv2.putText(box, text, at, font, size, (20, 20, 20), 3)
    cv2.putText(box, text, at, font, size, (250, 250, 250), 1)
    assert e.health(None, types.SimpleNamespace(boxes=lambda _: {"health": box})) == 0.5


@pytest.mark.parametrize("mark", [False, True])
def test_printed_digits_and_stray_marks_never_make_health_look_higher(mark):
    """1,500 made-up bars before the repair: PR 434's reader was too low in 1,005, the one before it too high in 1,249 with a mark."""
    rng, low = np.random.default_rng(5), 0
    for _ in range(300):
        w = int(rng.choice([204, 306, 408]))
        h, hp = max(9, round(w / 22)), float(rng.uniform(0.03, 1))
        b = np.full((h, w, 3), 45, np.uint8)
        b[:, : round(hp * w)] = (60, 60, 225) if hp < 0.3 else (60, 230, 150)
        text, font, size = f"{int(hp * 18000)}/18000", cv2.FONT_HERSHEY_SIMPLEX, h / 22
        (tw, th), _ = cv2.getTextSize(text, font, size, 1)
        at = ((w - tw) // 2, (h + th) // 2)
        cv2.putText(b, text, at, font, size, (20, 20, 20), 3)
        cv2.putText(b, text, at, font, size, (250, 250, 250), max(1, w // 200))
        if mark and hp < 0.85:
            x = int(rng.uniform(hp + 0.08, 0.98) * w)
            b[:, x : x + 3] = (60, 230, 150)
        got = e.health(None, types.SimpleNamespace(boxes=lambda _f: {"health": b}))
        assert got is not None and got <= hp + 0.05
        low += got < hp - 0.05
    assert low <= 45  # where digits hide the bar's end it can only be too low


def test_the_walking_screen_is_recognised_again_after_the_skill_corner_changed():
    rng = np.random.default_rng(3)
    walk = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    cooldown = walk.copy()
    cooldown[650:700, 1150:1260] //= 3  # skills greyed out after a heal
    hud = e.Hud(e.Hud.corner(walk))
    assert hud.score(walk) > 0.95
    assert hud.score(cooldown) < 0.55  # the old check: still "climbing"
    hud.learn(cooldown)  # seen while surely walking, twice in a row
    hud.learn(cooldown)
    assert hud.score(cooldown) > 0.95 and hud.score(walk) > 0.95
    other = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    assert hud.score(other) < 0.55  # a menu or climbing still is not walking


def test_a_half_faded_corner_is_never_learned_and_the_first_look_stays():
    rng = np.random.default_rng(4)
    walk = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    climb = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    fade = cv2.addWeighted(walk, 0.5, climb, 0.5, 0)
    hud = e.Hud(e.Hud.corner(walk))
    for full in (walk, fade, climb, walk):  # one look each, on the way to climbing
        hud.learn(full)
    assert len(hud.refs) == 1 and hud.score(climb) < 0.55
    for _ in range(20):  # many new looks: never more than eight, and the first is kept
        new = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
        hud.learn(new)
        hud.learn(new)
    assert len(hud.refs) == 8 and hud.score(walk) > 0.95
    guard = e.Guard(None, None, 0, hud, None)
    assert e.like_walking(new, guard.ref) > 0.95 and e.like_walking(climb, hud) < 0.55


def test_flat_or_interrupted_frames_cannot_teach_the_walking_screen():
    rng = np.random.default_rng(42)
    walk, other = rng.integers(0, 255, (2, 400, 640, 3), dtype=np.uint8)
    blank = np.zeros_like(walk)
    hud = e.Hud(e.Hud.corner(walk))
    hud.learn(blank)
    hud.learn(other)
    assert hud.score(other) < 0.55
    hud = e.Hud(e.Hud.corner(walk))
    hud.learn(other, frame=1)
    hud.learn(other, frame=3)  # frame 2 was rejected while the HUD was hidden
    assert hud.score(other) < 0.55
    hud.learn(other, frame=4)
    assert hud.score(other) > 0.95


def test_red_ground_behind_the_round_bar_ends_does_not_hide_a_full_green_bar():
    """2026-12-27: at sunset the red rock showed through the round ends of a full bar; the run stopped as unreadable."""
    import calibrate

    cal = calibrate.Calibration("t", (1920, 1080), (170, 123, 100), 100.0, confirmed=True, status={"health": [808 / 1920, 1004 / 1080, 1111 / 1920, 1017 / 1080]})  # fmt: skip
    img = np.full((1080, 1920, 3), (60, 90, 170), np.uint8)  # reddish rock (BGR)
    cv2.rectangle(
        img, (808, 1004), (1110, 1016), (60, 90, 200), -1
    )  # red ground all over the box
    cv2.rectangle(
        img, (813, 1005), (1101, 1015), (60, 230, 150), -1
    )  # the green bar, round ends left out
    hp = e.health(img, cal)
    assert hp is not None and hp > 0.9


@pytest.mark.parametrize("part", [0.05, 0.15, 0.3])
def test_a_nearly_empty_red_bar_on_red_ground_is_never_read_as_healthy(part):
    import calibrate

    cal = calibrate.Calibration("t", (1920, 1080), (170, 123, 100), 100.0, confirmed=True, status={"health": [808 / 1920, 1004 / 1080, 1111 / 1920, 1017 / 1080]})  # fmt: skip
    img = np.full((1080, 1920, 3), (60, 90, 200), np.uint8)
    cv2.rectangle(img, (811, 1004), (1107, 1016), (40, 40, 40), -1)
    cv2.rectangle(img, (811, 1004), (811 + int(296 * part), 1016), (60, 70, 230), -1)
    for extra in (False, True):
        if extra:  # a green spark on the bar
            cv2.rectangle(img, (950, 1004), (955, 1016), (60, 230, 150), -1)
        hp = e.health(img, cal)
        assert hp is None or hp <= 0.35


def test_red_specks_at_the_left_end_of_a_green_bar_are_not_a_red_bar():
    """2026-12-27: a full green bar with two red pixels at its left end was read as unknown (saved as low health)."""
    b = np.full((13, 303, 3), 45, np.uint8)
    b[1:12, 4:299] = (60, 230, 150)
    b[2:4, 0:3] = (60, 60, 230)
    assert e.health(None, types.SimpleNamespace(boxes=lambda _f: {"health": b})) > 0.95


def _cone(way, also=None, how=1.0):
    a = np.arange(120) * 3.0
    s = np.clip(1 - np.abs((a - way + 180) % 360 - 180) / 60, 0, None)
    if also is not None:
        s = np.maximum(
            s, how * np.clip(1 - np.abs((a - also + 180) % 360 - 180) / 60, 0, None)
        )
    return s


def test_a_camera_reading_that_turns_round_by_itself_is_not_believed():
    """First live run with a turning camera, 2026-12-27: 261 -> 138 degrees in a second without a turn, for five seconds."""
    v = memory.View()
    assert v.see(_cone(261)) == 261
    for _ in range(10):
        assert abs(v.see(_cone(258, also=138, how=1.3)) - 258) <= 3
    v.turned(90)  # an ordered turn is expected
    assert abs(v.see(_cone(350)) - 350) <= 2 and v.jumps == 10


def test_the_way_really_walked_and_time_put_a_wrong_camera_right():
    v = memory.View()
    v.see(_cone(100, also=280, how=1.2))  # the first reading was already wrong
    assert abs(v.cam - 280) <= 2
    assert v.walked(0, 102) and abs(v.cam - 100) <= 2
    assert not v.walked(0, 110)
    w = memory.View()
    w.see(_cone(0))
    seen = [
        w.see(_cone(180)) for _ in range(w.LOOKS)
    ]  # turned by hand, no cone near north
    assert seen[0] == 0 and abs(seen[-1] - 180) <= 2


def test_a_wrong_calibration_is_left_to_the_compass():
    v = memory.View()
    v.see(_cone(0))
    assert not v.walked(0, 90) and v.cam == 0  # no cone at 90: not a misreading


def test_heading_is_the_brightest_of_the_scores():
    w = __import__("pretend").World(1)
    for cam in (0, 87, 200, 330):
        w.cam = cam
        assert abs((e.heading(w.crop()) - cam + 180) % 360 - 180) <= 9
        assert len(e.heading_scores(w.crop())) == 120


def test_the_recorded_check_gives_numbers_only():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map/checks"))  # fmt: skip
    import recorded_camera

    w = __import__("pretend").World(2)
    crops = []
    for i in range(6):
        w.cam = 20.0 * i
        crops.append(w.crop())
    r = recorded_camera.compare(crops)
    assert r["faint"]["marks"] >= r["normal"]["marks"] and r["faint"]["far"] == 0
    assert r["faint"]["known"] >= r["normal"]["known"] > 0
    assert r["camera"] == {"jumps_plain": 0, "jumps_followed": 0, "apart_over_60": 0}


def _follow(turns, spots=lambda t: [], first=0.0, hand=None, seconds=60):
    """One look every 0.3 s and a turn every 3 s; no straight piece is ever walked. The longest wrong stretch in seconds.
    Cases by the second session (docs/outdoor-camera-results/break_view.py on outdoor-map-review)."""
    v, cam, now, longest = memory.View(), first, 0, 0
    for i in range(int(seconds / 0.3)):
        if i and i % 10 == 0:
            d = turns[(i // 10 - 1) % len(turns)]
            cam = (cam + d) % 360
            v.turned(d)
        if hand and i == round(hand[0] / 0.3):
            cam = (cam + hand[1]) % 360
        a = np.arange(120) * 3.0
        s = np.clip(1 - np.abs((a - cam + 180) % 360 - 180) / 90, 0, None)
        for where, how in spots(i * 0.3):
            s = s + how * np.clip(
                1 - np.abs((a - where + 180) % 360 - 180) / 90, 0, None
            )
        wrong = abs((v.see(s) - cam + 180) % 360 - 180) > 60
        now = now + 1 if wrong else 0
        longest = max(longest, now)
    return longest * 0.3


def test_a_bright_patch_of_ground_does_not_hold_the_camera_reading():
    assert _follow([45, 45, 45, -45, -45, -45], lambda t: [(0, 1.3)]) == 0


def test_a_wrong_direction_is_put_right_even_while_the_camera_keeps_turning():
    turns = [90, 45, 90, -45]
    assert _follow(turns, lambda t: [(180, 1.4)] if t < 1 else []) < 10
    assert _follow(turns, hand=(10, 150)) < 10
    assert _follow(turns, hand=(9, -90)) < 10  # the game ignored a turn
    assert _follow([45, -90, 135], lambda t: [(200, 1.3)] if t % 12 > 7 else []) == 0


def test_new_square_times_are_numbers_only(tmp_path, capsys):
    import importlib.util
    import json

    from pathlib import Path as P

    f = P(__file__).parents[1] / "devtools" / "outdoor_map" / "checks" / "new_square_times.py"  # fmt: skip
    spec = importlib.util.spec_from_file_location("new_square_times", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for name, start in (("explore-1227100000", 5), ("explore-1228020000", 40)):
        d = tmp_path / name
        d.mkdir()
        rows = [{"t": t, "squares": start + n, "at": [1, 2]} for t, n in ((1.0, 0), (2.0, 0), (3.1, 2), (9.0, 3))]  # fmt: skip
        rows.append({"t": 9.5, "teleport": {"ok": True, "why": "teleported"}})
        (d / "steps.jsonl").write_text("\n".join(map(json.dumps, rows)) + '\n{"t": 9')
        (d / "not_walking_0004.jpg").write_bytes(b"")
    out = tmp_path / "times.jsonl"
    assert m.main([str(tmp_path), "--since", "1227232200", "--out", str(out)]) == 0
    (row,) = map(json.loads, out.read_text().splitlines())
    assert row == {"run": "1228020000", "seconds": 9, "squares_at_start": 40, "squares_at_end": 43, "new": [[3, 2], [9, 1]], "climbs": [4], "teleports": [[10, True]]}  # fmt: skip
