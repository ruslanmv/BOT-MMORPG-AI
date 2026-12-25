"""Dev-only test worlds: labels come from the game itself and are fair (no game needed)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SIM_DIR = Path(__file__).resolve().parents[1] / "devtools" / "sim_games"
sys.path.insert(0, str(SIM_DIR))

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")


def test_carracing_bend_signs_and_gap():
    import carracing_run as cr

    # track tiles: (alpha, beta, x, y); beta rising = turning left (counter-clockwise)
    left = [(0, 0.06 * i, 0, i) for i in range(30)]
    right = [(0, -0.06 * i, 0, i) for i in range(30)]
    flat = [(0, 0.0, 0, i) for i in range(30)]
    assert cr.scene_for(cr.bend(left, 0)) == "left_turn"
    assert cr.scene_for(cr.bend(right, 0)) == "right_turn"
    assert cr.scene_for(cr.bend(flat, 0)) == "straight"
    assert cr.scene_for(0.2) is None  # in-between bends are left out


def test_scene_games_share_one_loader(tmp_path):
    from PIL import Image

    import train_from_sim as tfs

    run = tmp_path / "run"
    run.mkdir()
    rows = [("straight", 0), ("left_turn", 1), (None, 2), ("right_turn", 3)]
    with open(run / "truth.jsonl", "w") as f:
        for scene, i in rows:
            Image.new("RGB", (8, 8)).save(run / f"f{i}.png")
            f.write(json.dumps({"frame": f"f{i}.png", "scene": scene}) + "\n")
    classes, got = tfs.load_rows("carracing", [run], balanced=False)
    assert classes == ["left_turn", "straight", "right_turn"]
    assert [r["label"] for r in got] == ["straight", "left_turn", "right_turn"]
    assert set(tfs.SCENE_CLASSES) <= set(tfs.SIZE) and set(tfs.SIZE) <= set(tfs.BLOCK)


def test_crafter_reads_the_tile_the_player_faces():
    import crafter_run as cf

    class P:
        pos, facing = (5, 5), (1, 0)

    world = {(6, 5): ("tree", None), (4, 5): ("grass", None)}
    assert cf.facing_scene(world, P) == "tree"
    world[(6, 5)] = ("water", object())  # a creature in the way: left out
    assert cf.facing_scene(world, P) is None
    world[(6, 5)] = ("diamond", None)  # rare blocks are left out
    assert cf.facing_scene(world, P) is None


def test_vizdoom_finds_the_biggest_real_monster():
    import vizdoom_run as vd

    class L:
        def __init__(self, name, x, w=20, h=30):
            self.object_name, self.x, self.y, self.width, self.height = (
                name,
                x,
                50,
                w,
                h,
            )

    assert vd.monster_scene([]) == "none"
    assert vd.monster_scene([L("DoomImp", 10)]) == "left"
    assert vd.monster_scene([L("Demon", 150)]) == "center"
    assert vd.monster_scene([L("Demon", 280)]) == "right"
    assert vd.monster_scene([L("Demon", 100)]) is None  # between zones: left out
    assert vd.monster_scene([L("BulletPuff", 150), L("DoomImpBall", 10)]) == "none"
    assert (
        vd.monster_scene([L("DoomImp", 150, 4, 4)]) is None
    )  # too small to see: left out
    assert (
        vd.monster_scene([L("DoomImp", 10, 10, 15), L("Demon", 280, 40, 50)]) == "right"
    )


def test_lunar_pad_side_and_fair_gaps():
    import lunar_run as ln

    # pad from x=8 to x=12; the lander must be on screen
    assert ln.pad_scene(4.0, 8, 12, 6) == "pad_right"
    assert ln.pad_scene(16.0, 8, 12, 6) == "pad_left"
    assert ln.pad_scene(10.0, 8, 12, 6) == "pad_below"
    assert ln.pad_scene(8.2, 8, 12, 6) is None  # near the pad's edge: left out
    assert ln.pad_scene(10.0, 8, 12, 13.0) is None  # above the screen: left out


def test_nethack_neighbours_from_the_game_map():
    nh = pytest.importorskip("nle.nethack")
    import nethack_run as nr

    floor = nh.GLYPH_CMAP_OFF + 19
    door = nh.GLYPH_CMAP_OFF + 15  # closed door, drawn in orange
    doorless = nh.GLYPH_CMAP_OFF + 12  # looks like floor
    grid = [[floor] * 5 for _ in range(5)]
    assert nr.neighbours_scene(grid, 2, 2) == "open"
    grid[1][2] = door
    assert nr.neighbours_scene(grid, 2, 2) == "doorway"
    grid[3][3] = nh.GLYPH_MON_OFF  # a monster beats the door
    assert nr.neighbours_scene(grid, 2, 2) == "creature"
    grid2 = [[floor] * 5 for _ in range(5)]
    grid2[2][1] = doorless
    assert nr.neighbours_scene(grid2, 2, 2) is None  # can't be seen: left out


def test_miniworld_box_side_needs_engine_and_picture_to_agree():
    import miniworld_run as mw

    # looking along +x: a box ahead-left (z negative is to the left in Miniworld)
    assert mw.box_angle((0, 0, 0), (1, 0, 0), (5, 0, 0)) == pytest.approx(0.0)
    assert mw.box_angle((0, 0, 0), (1, 0, 0), (5, 0, -2)) > 0  # + is left
    assert mw.box_scene(True, 25.0, red=300, red_angle=24.0) == "left"
    assert mw.box_scene(True, -25.0, red=300, red_angle=-23.0) == "right"
    assert mw.box_scene(True, 2.0, red=300, red_angle=1.0) == "ahead"
    assert (
        mw.box_scene(True, -4.0, red=300, red_angle=-30.0) is None
    )  # disagree: left out
    assert mw.box_scene(False, 90.0, red=0) == "not_visible"
    assert (
        mw.box_scene(False, 3.0, red=400) is None
    )  # engine says hidden, picture shows it
    pic = np.zeros((120, 160, 3), np.uint8)
    pic[50:60, 10:20] = (200, 0, 0)  # red on the left side
    n, ang = mw.red_box(pic)
    assert n == 100 and ang > 25


def test_kaz_danger_from_the_lowest_zombie():
    import kaz_run as kz

    assert kz.danger_scene([]) == "safe"
    assert kz.danger_scene([100.0, 300.0]) == "safe"  # all in the top half
    assert kz.danger_scene([100.0, 600.0]) == "danger"  # one near the defenders
    assert kz.danger_scene([420.0]) is None  # in between: left out


def test_stk_bend_sign_matches_the_game_and_test_tracks_stay_out():
    import factory
    import stk_run as sk

    # a straight segment along +z, then one turning towards -x: in STK's left-handed
    # world (x right, z forward) -x is LEFT, which the game AI steers negative for
    nodes = [
        ((0, 0, 0), (0, 0, 10)),
        ((0, 0, 10), (0, 0, 20)),
        ((0, 0, 20), (-10, 0, 30)),
    ]
    dists = [(0, 10), (10, 20), (20, 34)]
    deg = sk.bend_deg(nodes, dists, 0, ahead_m=15)
    assert deg > 0 and sk.scene_for(deg) == "left_turn"
    assert sk.scene_for(5.0) == "straight" and sk.scene_for(20.0) is None
    args = factory.recorder_args("stk", 2000, 3)
    tracks = args[0].split("=", 1)[1].split(",")
    assert tracks and not set(tracks) & set(factory.STK_TEST_TRACKS)


def test_flightgear_bank_labels_and_airport_split():
    import factory
    import fg_run

    assert (
        fg_run.bank_scene(-30.0) == "bank_left"
        and fg_run.bank_scene(25.0) == "bank_right"
    )
    assert (
        fg_run.bank_scene(2.0) == "level" and fg_run.bank_scene(10.0) is None
    )  # in between
    args = factory.recorder_args("flightgear", 900, 5)
    airports = args[0].split("=", 1)[1].split(",")
    assert airports and not set(airports) & set(factory.FG_TEST_AIRPORTS)


def test_stk_kart_close_from_positions():
    import stk_run as sk

    me, front = (0, 0, 0), (0, 0, 1)  # facing +z
    assert sk.kart_scene(sk.karts_around(me, front, [(0.5, 0, 8)])) == "kart_close"
    assert (
        sk.kart_scene(sk.karts_around(me, front, [(0, 0, -5), (20, 0, 10)])) == "clear"
    )
    assert (
        sk.kart_scene(sk.karts_around(me, front, [(0, 0, 20)])) is None
    )  # 12-35 m: left out


def test_luanti_block_labels_and_recorder_args():
    import factory
    import mt_run

    assert mt_run.scene_of("air", -0.3) == "sky"
    assert mt_run.scene_of("air", 0.2) is None  # looking down at nothing: no label
    assert mt_run.scene_of("default:water_source") == "water"
    assert mt_run.scene_of("default:leaves") == "leaves"
    assert mt_run.scene_of("default:tree") == "tree"
    assert mt_run.scene_of("ethereal:bamboo_grass") == "ground"  # biome grass merged
    assert mt_run.scene_of("default:dirt_with_grass") == "ground"
    assert mt_run.scene_of("default:sandstone") != "sand"
    assert mt_run.scene_of("default:desert_sand") == "sand"
    assert mt_run.scene_of("default:snowblock") == "snow"
    assert mt_run.scene_of("default:cobble") == "stone"
    args = factory.recorder_args("luanti", 1000, 7)
    assert "--seed=7" in args and any(a.startswith("--port=") for a in args)


def test_factory_advise_ranks_missing_and_weak_models(tmp_path, monkeypatch):
    import factory

    monkeypatch.setattr(factory, "JOBS", tmp_path)
    monkeypatch.setattr(factory, "SCOREBOARD", tmp_path / "scoreboard.jsonl")
    games = {
        "a": {"installed": True, "current_model": None, "published": None},
        "b": {"installed": True, "current_model": "m1", "published": "x/b"},
        "c": {"installed": True, "current_model": "m2", "published": None},
        "d": {"installed": False, "current_model": None, "published": None},
        "e": {"installed": True, "current_model": "m3", "published": None},
    }
    monkeypatch.setattr(factory, "status", lambda: {"games": games, "recent_jobs": []})
    fresh = {"correct": 9, "pictures": 10, "baseline_always_most_common": {}}
    factory.remember(
        "b", "current", "bb", tmp_path / "t", {**fresh, "macro_f1": 0.75,
        "per_class_f1": {"left": 0.4, "right": 0.95}}
    )  # fmt: skip
    factory.remember(
        "c", "current", "cc", tmp_path / "t", {**fresh, "macro_f1": 0.96,
        "per_class_f1": {"x": 0.95}}
    )  # fmt: skip
    plan = factory.advise()["plan"]
    order = [p["sim"] for p in plan]
    assert order[0] == "a" and plan[0]["next"] == "make"  # no model first
    assert order.index("e") < order.index("b") < order.index("c")
    assert next(p for p in plan if p["sim"] == "e")["next"] == "measure"
    b = next(p for p in plan if p["sim"] == "b")
    assert b["next"] == "optimize" and "left (0.40)" in b["why"]
    assert next(p for p in plan if p["sim"] == "d")["next"] == "install"
    assert [r["sim"] for r in factory.scores("b")] == ["b"]


def test_smartbase_benchmark_keeps_class_mix_and_leaves_target_out(tmp_path):
    import base_benchmark as bb

    x = np.zeros((100, 2, 2, 3), np.uint8)
    y = np.array([0] * 80 + [1] * 20)
    xs, ys = bb.fraction(x, y, 0.25, seed=1)
    assert (ys == 0).sum() == 20 and (ys == 1).sum() == 5  # same mix, a quarter
    assert bb.fraction(x, y, 1.0, 0)[1] is y
    with pytest.raises(SystemExit, match="leave it out"):
        bb.main(
            ["--sources", "stk=stk-train", "--target", "stk_karts",
             "--target-train", "x", "--target-test", "y", "--out", str(tmp_path)]
        )  # fmt: skip


def test_smartbase_factory_versions_and_families(tmp_path, monkeypatch):
    import base_factory as bf

    monkeypatch.setattr(bf, "STORE", tmp_path)
    assert bf.next_version("smartbase-racing-mobilenet") == "v1"
    (tmp_path / "smartbase-racing-mobilenet" / "v1").mkdir(parents=True)
    (tmp_path / "smartbase-racing-mobilenet" / "v2").mkdir()
    assert bf.next_version("smartbase-racing-mobilenet") == "v3"  # never reuses one
    assert set(bf.FAMILY_GAMES["universal"]) == set(bf.GAMES)
    assert all(g in bf.GAMES for gs in bf.FAMILY_GAMES.values() for g in gs)
    listed = bf.list_store()  # empty folders are reported, not used
    assert listed and all("error" in x for x in listed)


def test_supertux_levels_split_by_name_never_overlap():
    import stx_run as sx

    assert sx.split_of("icy_valley") == sx.split_of("icy_valley")  # stable
    names = [f"level_{i}" for i in range(200)]
    test = [n for n in names if sx.split_of(n) == "test"]
    assert 30 < len(test) < 70  # about one in four
    assert "worldmap" in sx.SKIP and "cutscene" in sx.SKIP  # not real play


def test_wesnoth_maps_split_and_factions():
    import wesnoth_run as wr

    assert wr.split_of("The_Freelands") == wr.split_of("The_Freelands")
    names = [f"map_{i}" for i in range(300)]
    test = [n for n in names if wr.split_of(n) == "test"]
    assert 70 < len(test) < 130  # about one in three
    assert len(wr.LABELS) == 6 and set(wr.FACTIONS.values()) >= {
        "Drakes",
        "Undead",
        "Knalgan Alliance",
    }


def test_openttd_skips_off_map_views(tmp_path):
    from PIL import Image

    import ottd_run as ot

    Image.new("RGB", (64, 48), (0, 0, 0)).save(tmp_path / "black.png")
    Image.new("RGB", (64, 48), (40, 120, 40)).save(tmp_path / "grass.png")
    assert not ot.usable(tmp_path / "black.png") and ot.usable(tmp_path / "grass.png")
    ot.config(tmp_path / "c.cfg", "arctic")
    assert "landscape = arctic" in (tmp_path / "c.cfg").read_text()


def test_factory_openttd_uses_new_map_seeds():
    import factory

    a, b = (
        factory.recorder_args("openttd", 480, 1),
        factory.recorder_args("openttd", 240, 5001),
    )
    assert (
        "--games=24" in a and "--seed=1" in a and "--seed=5001" in b
    )  # disjoint map seeds


def test_endless_sky_save_and_system_split(tmp_path):
    import es_run as es

    names = [f"system_{i}" for i in range(200)]
    test = [n for n in names if es.split_of(n) == "test"]
    assert 30 < len(test) < 70  # about one in four, by star system
    if not es.DATA.exists():
        pytest.skip("Endless Sky data not installed")
    es.write_save(tmp_path, "Rutilicus", "New Boston")
    save = (tmp_path / "saves" / "Test Pilot.txt").read_text()
    assert 'planet "New Boston"' in save and "\tcrew 1" in save and "attributes" in save
    assert not set(s for s, _ in es.planets("train")) & set(
        s for s, _ in es.planets("test")
    )


def test_widelands_theme_and_per_theme_split():
    import wl_run as wl

    assert wl.theme_of('name="X"\ntheme="winter"\n') == "winter"
    assert wl.theme_of('theme="moon"') is None
    if not wl.MAPS.exists():
        pytest.skip("Widelands not installed")
    tr, te = wl.maps("train"), wl.maps("test")
    assert not {m for _, m in tr} & {m for _, m in te}
    assert {t for t, _ in te} == {t for t, _ in tr}  # every theme in both splits


def test_widelands_skips_open_water(tmp_path):
    from PIL import Image

    import wl_run as wl

    Image.new("RGB", (64, 46), (30, 70, 160)).save(tmp_path / "sea.png")
    Image.new("RGB", (64, 46), (60, 120, 40)).save(tmp_path / "land.png")
    assert wl.mostly_water(tmp_path / "sea.png") and not wl.mostly_water(
        tmp_path / "land.png"
    )


def test_trainer_labels_match_published_supertux_model():
    import train_from_sim as t

    # the published autoteach-supertux-world has three answers; videos and fresh
    # tests must use the same list, or night frames silently disappear
    assert t.SCENE_CLASSES["supertux"] == ["ice", "forest", "night"]


def test_factory_makes_an_evidence_video_with_the_local_model(tmp_path, monkeypatch):
    import subprocess as sp

    import factory

    monkeypatch.setattr(factory, "VIDEOS", tmp_path)
    job = factory.Job.__new__(factory.Job)
    job.status, steps = {"job": "j1"}, []
    job.step = lambda stage, **kw: steps.append((stage, kw))
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["cwd"] = cmd, kw.get("cwd")
        (tmp_path / "openttd-j1.mp4").write_bytes(b"x")
        return sp.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(factory.subprocess, "run", fake_run)
    out = factory.evidence_video(job, "openttd", "/b/bundle", tmp_path / "ottd-test")
    assert out.endswith("openttd-j1.mp4") and steps[-1][0] == "evidence_video"
    assert (
        "--bundle" in seen["cmd"]
        and "/b/bundle" in seen["cmd"]
        and "ottd-test" in seen["cmd"]
    )
    assert (
        seen["cwd"] == factory.REPO
    )  # the video script reads runs relative to the repo

    monkeypatch.setattr(
        factory.subprocess,
        "run",
        lambda cmd, **kw: sp.CompletedProcess(cmd, 1, "", "boom"),
    )
    (tmp_path / "openttd-j1.mp4").unlink()
    assert (
        factory.evidence_video(job, "openttd", "/b", tmp_path / "t") is None
    )  # reported


def test_publishing_refuses_a_model_without_its_evidence_video(tmp_path):
    pytest.importorskip("torch")
    sys.path.insert(0, str(SIM_DIR.parent / "model_store"))
    import admin

    base = ["publish", str(tmp_path), "--name", "autoteach-x", "--title", "X",
            "--game", "X", "--genre", "other", "--license", "mit"]  # fmt: skip
    with pytest.raises(SystemExit, match="evidence video"):
        admin.main(base)
    with pytest.raises(SystemExit, match="existing .mp4"):
        admin.main([*base, "--video", str(tmp_path / "missing.mp4")])


def test_stk_drive_steer_bins_and_pursuit_direction():
    import stk_drive as sd
    import train_from_sim as t

    assert t.SCENE_CLASSES["stk_drive"] == sd.BIN_NAMES  # trainer and driver agree
    assert sd.steer_bin(-0.9) == "hard_left" and sd.steer_bin(0.05) == "straight"
    assert sd.steer_bin(0.5) == "right"
    # facing +z, target straight ahead -> no steer; target off to one side -> steer
    loc, front = (0, 0, 0), (0, 0, 1)
    assert sd.pursuit_steer(loc, front, (0, 0, 10)) == 0.0
    left, right = (
        sd.pursuit_steer(loc, front, (5, 0, 5)),
        sd.pursuit_steer(loc, front, (-5, 0, 5)),
    )
    assert left == -right and abs(left) > 0.5  # symmetric, and clipped to -1..1
    nodes = [((0, 0, 0), (0, 0, 10)), ((0, 0, 10), (0, 0, 20))]
    dists = [(0.0, 10.0), (10.0, 20.0)]
    assert sd.lookahead_point(nodes, dists, 20.0, 5.0, 10.0) == [0.0, 0.0, 15.0]
    assert sd.lookahead_point(nodes, dists, 20.0, 15.0, 10.0) == [
        0.0,
        0.0,
        5.0,
    ]  # wraps


def test_carracing_drive_bins_speed_rule_and_safe_adapter():
    import cr_drive as cd

    assert [cd.steer_bin(s) for s in (-1, -0.3, 0.0, 0.3, 1)] == [
        "hard_left", "left", "straight", "right", "hard_right",
    ]  # fmt: skip
    assert set(cd.STEER_BINS) == {
        "hard_left",
        "left",
        "straight",
        "right",
        "hard_right",
    }
    slow, fast = cd.speed_rule(10.0), cd.speed_rule(cd.TARGET_KMH + 20)
    assert (
        slow["gas"] > 0
        and slow["brake"] == 0
        and fast["gas"] == 0
        and fast["brake"] > 0
    )
    assert cd.parse_seeds("1-3,7") == [1, 2, 3, 7]
    # every non-teacher driver is labelled honestly in the event log
    assert cd.SOURCE == {"teacher": "teacher", "teacher_rule": "teacher", "smooth_teacher": "teacher",
                         "student": "hybrid", "student_smooth": "hybrid",
                         "straight": "baseline", "random": "baseline"}  # fmt: skip
    assert (
        cd.CarRacingAdapter.game_id
        in __import__(
            "bot_mmorpg.plugins.gameplay.adapter", fromlist=["x"]
        ).ALLOWED_OFFLINE_GAMES
    )


def test_fg_steady_gusts_are_the_same_for_every_controller():
    import fg_steady as fs

    plan = fs.gust_plan(3)
    assert plan == fs.gust_plan(3) and plan != fs.gust_plan(4) or len(plan) > 1
    assert [t for t, _ in plan] == list(
        range(4, 58, 8)
    )  # every 8 s, inside the 60 s run
    assert all(a in (-0.5, 0.5) for _, a in plan)
    t0, a0 = plan[0]
    assert (
        fs.gust_at(plan, t0 + 0.5) == a0
        and fs.gust_at(plan, t0 + fs.GUST_S + 0.1) is None
    )


def test_zad_fight_baseline_rules():
    import random
    import types

    import zad_fight as zf

    class U:
        def __init__(self, i, x, hp):
            self._i, self._x, self._hp = i, x, hp

        def id(self):
            return self._i

        def position(self):
            return (self._x, 0.0)

        def health(self, ratio=False):
            return self._hp

    acts = types.SimpleNamespace(
        attack=lambda units, target: ("attack", [u.id() for u in units], target.id())
    )
    za = types.SimpleNamespace(actions=acts)
    mine, theirs = [U(1, 0, 1.0), U(2, 10, 1.0)], [U(7, 2, 0.9), U(8, 12, 0.2)]
    rnd = random.Random(0)
    assert zf.orders("idle", mine, theirs, 0, rnd, za, {}) == []
    assert zf.orders("nearest", mine, theirs, 0, rnd, za, {}) == [
        ("attack", [1], 7),
        ("attack", [2], 8),
    ]
    assert zf.orders("focus", mine, theirs, 0, rnd, za, {}) == [("attack", [1, 2], 8)]
    mem = {}
    first = zf.orders("random", mine, theirs, 0, rnd, za, mem)
    assert (
        first[0][2] in (7, 8)
        and zf.orders("random", mine, theirs, 1, rnd, za, mem) == first
    )  # kept until step 10
    assert zf.orders("nearest", mine, [], 0, rnd, za, {}) == []


def test_ottd_route_parses_seeds_and_money_log():
    import ottd_route as r

    assert r.parse_seeds("2000-2002,2005") == [2000, 2001, 2002, 2005]
    log = (
        "dbg: [script] [0] [I] BOTSTAT month 1992-11 bank=150000 loan=100000 vehicles=5 profit_this_year=9000\n"
        "dbg: [script] [0] [I] BOTSTAT month 1992-12 bank=139381 loan=100000 vehicles=5 profit_this_year=-12\n"
    )
    last = [m.groups() for m in r.MONTH.finditer(log)][-1]
    assert last == ("1992", "12", "139381", "100000", "5", "-12")
    assert set(r.MODES) == {"idle", "planner", "random"}
    assert (r.AI_DIR / "main.nut").exists() and (r.AI_DIR / "info.nut").exists()


def test_zad_fight_army_plan_varies_per_seed_and_is_stable():
    import zad_fight as zf

    plans = [zf.army_plan(s) for s in range(1, 11)]
    assert plans[0] == zf.army_plan(1)  # same seed, same fight
    assert len({(len(p["ours"]), len(p["enemy"])) for p in plans}) > 2  # armies vary
    for p in plans:
        assert 1 <= len(p["enemy"]) <= 3 and 0 <= len(p["ours"]) <= 2
        assert all(t in zf.ENEMY_EXTRA for t in p["enemy"])
        assert all(t in zf.OURS_EXTRA for t in p["ours"])
        assert abs(p["meet_dx"]) <= 40 and abs(p["meet_dz"]) <= 40


def test_wz_result_rule_and_picker():
    import wz_match as wm
    import wz_picker as wp

    alive = {"defeated": False, "extracted": 100}
    beaten = {"defeated": True, "extracted": 900}
    assert wm.decide(alive, beaten) == 0 and wm.decide(beaten, alive) == 1
    assert (
        wm.decide(
            {"defeated": False, "extracted": 5}, {"defeated": False, "extracted": 9}
        )
        == 1
    )
    assert wm.decide(alive, dict(alive)) is None and wm.decide({}, alive) is None
    # cobra beats everyone in training; nexus beats cobra only
    rows = []
    for a, b in wp.pairs():
        w = 0 if a == "cobra" else 1 if b == "cobra" else 0
        if {a, b} == {"cobra", "nexus"}:
            w = 0 if a == "nexus" else 1
        rows.append({"p0": a, "p1": b, "winner": w})
    m = wp.train_picker(rows)
    assert m["pick"]["cobra"] == "nexus" and m["pick"]["semperfi"] == "cobra"
    j = wp.judge(rows, rows)
    assert (
        set(j["test"]) == {"picker", "fixed", "random"}
        and j["test"]["picker"] >= j["test"]["random"]
    )


def test_wes_picker_scores_draws_as_half_and_picks_counters():
    import wes_picker as wp

    rows = []
    for a, b in wp.pairs():
        w = (
            0 if a == "Drakes" else 1 if b == "Drakes" else None
        )  # Drakes beat all, rest draw
        if {a, b} == {"Drakes", "Undead"}:
            w = 0 if a == "Undead" else 1
        rows.append({"p0": a, "p1": b, "winner": w, "error": None})
    rows.append(
        {
            "p0": "Rebels",
            "p1": "Undead",
            "winner": 0,
            "error": "no GAME_END_TURN in the log",
        }
    )
    t = wp.score_table(rows)
    assert (
        wp.rate(t, "Rebels", "Loyalists") == 0.5
    )  # draws are half a point; errors skipped
    m = wp.train_picker(rows)
    assert m["pick"]["Drakes"] == "Undead" and m["pick"]["Rebels"] == "Drakes"
    assert (
        wp.judge(rows, rows)["test"]["picker"] >= wp.judge(rows, rows)["test"]["random"]
    )


def test_battlesnake_planner_avoids_walls_pockets_and_risky_heads():
    import importlib.util
    from pathlib import Path

    p = Path(__file__).resolve().parents[1] / "devtools" / "battlesnake" / "snakes.py"
    spec = importlib.util.spec_from_file_location("bs_snakes", p)
    bs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bs)

    def snake(sid, body, health=90):
        pts = [{"x": x, "y": y} for x, y in body]
        return {
            "id": sid,
            "head": pts[0],
            "body": pts,
            "length": len(pts),
            "health": health,
        }

    me = snake("me", [(0, 5), (0, 4), (0, 3)])
    state = {
        "board": {"width": 11, "height": 11, "food": [], "snakes": [me]},
        "you": me,
    }
    assert bs.planner_move(state) in (
        "up",
        "right",
    )  # never into the wall (left) or itself (down)
    # a longer rival head next to the square up: prefer the safe square
    rival = snake("r", [(0, 7), (1, 7), (2, 7), (3, 7)])
    state = {
        "board": {"width": 11, "height": 11, "food": [], "snakes": [me, rival]},
        "you": me,
    }
    assert bs.planner_move(state) == "right"
    # hungry: go toward the food when the room is the same
    me2 = snake("me", [(5, 5), (5, 4), (5, 3)], health=20)
    state = {
        "board": {
            "width": 11,
            "height": 11,
            "food": [{"x": 8, "y": 5}],
            "snakes": [me2],
        },
        "you": me2,
    }
    assert bs.planner_move(state) == "right"


def test_zad_fight_stalled_picks_only_soldiers_that_stood_still():
    """0 A.D. setup v3: only enemy soldiers that moved <= 1 m since the last check are re-ordered."""
    import zad_fight as zf

    class E:
        def __init__(self, i, x, z):
            self._i, self._p = i, (x, z)

        def id(self):
            return self._i

        def position(self):
            return self._p

    before = {1: (0.0, 0.0), 2: (10.0, 10.0)}
    now = [E(1, 0.5, 0.3), E(2, 14.0, 10.0), E(3, 5.0, 5.0)]  # 3 is new: not judged yet
    assert [e.id() for e in zf.stalled(now, before)] == [1]
    assert zf.stalled(now, {}) == []


def test_zad_fight_focus_near_prefers_close_weak_enemies():
    """0 A.D.: focus_near hits the weakest enemy near our army, else the nearest enemy."""
    import zad_fight as zf

    class U:
        def __init__(self, i, x, z, hp=1.0):
            self._i, self._p, self._hp = i, (x, z), hp

        def id(self):
            return self._i

        def position(self):
            return self._p

        def health(self, ratio=False):
            return self._hp

    class Actions:
        @staticmethod
        def attack(units, target):
            return target.id()

        @staticmethod
        def walk(units, x, z):
            return ("walk", x, z)

    class ZA:
        actions = Actions

    mine = [U(1, 0, 0), U(2, 2, 0)]
    far_weak, near_strong, near_weak = (
        U(10, 200, 0, 0.1),
        U(11, 10, 0, 0.9),
        U(12, 20, 0, 0.5),
    )
    assert zf.orders(
        "focus_near", mine, [far_weak, near_strong, near_weak], 0, None, ZA, {}
    ) == [12]
    # nobody near: the nearest enemy; out of sight (> SIGHT_M), so walk toward it first
    assert zf.orders(
        "focus_near", mine, [far_weak, U(13, 300, 0, 0.2)], 0, None, ZA, {}
    ) == [("walk", 200, 0)]


def test_zad_fight_focus_near_sends_an_order_only_when_the_target_changes():
    """0 A.D.: re-sending the same attack order restarts the approach, so focus_near doesn't."""
    import zad_fight as zf

    class U:
        def __init__(self, i, x, z, hp=1.0):
            self._i, self._p, self._hp = i, (x, z), hp

        def id(self):
            return self._i

        def position(self):
            return self._p

        def health(self, ratio=False):
            return self._hp

    class Actions:
        @staticmethod
        def attack(units, target):
            return target.id()

    class ZA:
        actions = Actions

    mine, theirs, mem = [U(1, 0, 0)], [U(5, 10, 0, 0.5), U(6, 12, 0, 0.9)], {}
    assert zf.orders("focus_near", mine, theirs, 0, None, ZA, mem) == [5]
    assert zf.orders("focus_near", mine, theirs, 10, None, ZA, mem) == []
    assert zf.orders("focus_near", mine, theirs[1:], 20, None, ZA, mem) == [6]


def test_carracing_visible_swings_count_slow_swings_and_skip_tiny_ones():
    import cr_drive as cd

    assert cd.visible_swings([]) == 0
    assert cd.visible_swings([0.0, 0.03] * 50) == 0  # tiny shaking nobody sees
    assert cd.visible_swings([0.0, 0.5, 0.0, 0.5]) == 2  # fast wobble
    slow = [i * 0.04 for i in range(6)]  # 0 -> 0.2 in steps far below 0.05
    assert cd.visible_swings(slow + slow[::-1] + slow) == 2
    assert cd.visible_swings([i * 0.01 for i in range(100)]) == 0  # one steady turn
