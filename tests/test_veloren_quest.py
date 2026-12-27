"""Veloren quest player: loopback only, a really new map per seed, routes, dialogue parsing, turned training scenes."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

DIR = Path(__file__).resolve().parents[1] / "devtools" / "veloren"


def _load(name):
    sys.path.insert(0, str(DIR))
    spec = importlib.util.spec_from_file_location(name, DIR / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_server_settings_are_loopback_only_and_make_a_new_map(tmp_path):
    q = _load("quest_env")
    text = (DIR / "server_settings.ron").read_text(encoding="utf-8")
    t = q.loopback_settings(text, 1301, 14120, tmp_path)
    assert "0.0.0.0" not in t and "[::]" not in t and '"127.0.0.1:14120"' in t
    assert (
        "auth_server_address: None" in t
        and "Global(PvE)" in t
        and "world_seed: 1301" in t
    )
    assert (
        "day_length: 100000.0" in t and "start_time: 39600.0" in t
    )  # villagers only work by day
    assert (
        "map_file: Some(Save(" in t
    )  # without a map file every seed is the same built-in land
    (tmp_path / "world.map").write_bytes(b"x")
    assert "map_file: Some(Load(" in q.loopback_settings(text, 1301, 14120, tmp_path)


def test_questbot_refuses_any_server_that_is_not_this_pc():
    src = (DIR / "questbot" / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'addr.starts_with("127.0.0.1:")' in src and "std::process::exit(2)" in src


def test_route_goes_around_a_cliff_and_ends_at_the_goal():
    p = _load("quest_player")
    alt = {
        (x, y): (200.0 if x == 5 and y != 9 else 100.0)
        for x in range(12)
        for y in range(12)
    }
    r = p.plan_route(alt, 0.0, (40.0, 40.0), (330.0, 40.0))
    assert r[-1] == (330.0, 40.0)
    assert any(int(x // 32) == 5 and int(y // 32) == 9 for x, y in r)  # through the gap


def test_game_texts_are_read():
    p = _load("quest_player")
    msg = 'Localized { key: "npc-response-quest-messenger-ask", args: {"coins": Nat(212), "name": Content(Plain("Leseph")), "site": Content(Plain("Oak"))} }'
    assert p.arg(msg, "coins") == "212" and p.arg(msg, "name") == "Leseph"
    assert (
        p.option(
            {"options": [[0, 'key: "common-yes"'], [1, 'key: "common-no"']]},
            "common-no",
        )
        == 1
    )
    assert (
        p.time_limit({"from": (0, 0), "target": (1000, 0)}) == 560
        and p.time_limit({"from": (0, 0), "target": (9, 0)}) == 300
    )


def test_turned_scenes_keep_label_goal_and_ground_together():
    torch = pytest.importorskip("torch")
    n, t = _load("quest_net"), _load("quest_train")
    h = torch.zeros(1, 25, 25)
    h[0, 12, 20] = 5  # a bump to the east (+x)
    s = torch.zeros(1, n.N_SCALAR)
    s[0, 0] = 1.0  # goal to the east
    d = torch.tensor([n.direction_class(1, 0)])
    for k in range(4):
        for m in (False, True):
            h2, _, s2, d2 = t.turn(h, h.clone(), s, d, k, m)
            y, x = [int(v) for v in (h2[0] == 5).nonzero()[0]]
            a = float(d2[0]) / n.N_DIR * 2 * math.pi
            assert (round(math.cos(a)), round(math.sin(a))) == (
                round(float(s2[0, 0])),
                round(float(s2[0, 1])),
            )
            assert ((x - 12) // 8, (y - 12) // 8) == (
                round(float(s2[0, 0])),
                round(float(s2[0, 1])),
            )


def test_character_lets_go_of_a_wall_only_when_the_way_leads_down():
    p = _load("quest_player")
    h = [0] * 625
    o = {"ground": False, "water": False, "state": "Climb(Data {", "h": h}
    assert not p.should_let_go(o, 1, 0)  # level ahead: climb on
    for x in (13, 14):
        h[12 * 25 + x] = -4
    assert p.should_let_go(o, 1, 0) and not p.should_let_go(o, -1, 0)
    assert not p.should_let_go({**o, "ground": True}, 1, 0)
    for x in (13, 14):
        h[12 * 25 + x] = -13
    assert not p.should_let_go(o, 1, 0)  # too deep: a fall like that hurts


def test_route_lesson_marks_the_way_and_steadies_the_step():
    np = pytest.importorskip("numpy")
    t, n = _load("quest_train"), _load("quest_net")
    r = np.full((2, 24, 3), 127, np.int8)
    r[0, :4] = [
        [0, 1, 0],
        [0, 2, 0],
        [0, 3, 0],
        [1, 3, 0],
    ]  # first north although the next block flickers east
    mask, d = t.route_lesson(
        r,
        np.zeros((2, n.N_SCALAR), np.float32),
        np.array([0, 5], np.int8),
        np.array([0, 0]),
    )
    assert mask[0].sum() == 4 and mask[0, 13, 12] == 1 and mask[1].sum() == 0
    assert d.tolist() == [
        n.direction_class(0, 1),
        5,
    ]  # no route: the teacher's own step stays


def test_plan_walks_around_a_wall():
    torch = pytest.importorskip("torch")
    n = _load("quest_net")
    h = torch.zeros(1, 25, 25)
    h[0, 4:, 14] = 7  # a wall to the east, open only at the south end (small y)
    s = torch.zeros(1, n.N_SCALAR)
    s[0, 0], s[0, 2] = 1.0, 8 / 60  # goal 8 m east, behind the wall
    cost, moves = n.plan(h, torch.zeros(1, 25, 25, dtype=torch.uint8), s)
    way, _ = n.hint(cost, moves)
    assert float(cost[0, 12, 20]) < 1.0 < 12 < float(cost[0, 12, 12]) < 40
    assert float(way[0, 1]) < -0.5  # go south first, not into the wall


def test_heavy_jobs_are_small_and_one_at_a_time(tmp_path, monkeypatch):
    import subprocess

    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    with pytest.raises(SystemExit, match="too much"):
        gentle.check_size(worlds=8, players=40)  # what the PC lost power under
    gentle.check_size(worlds=2, players=6)
    monkeypatch.setenv("BOTMMO_MAX_THREADS", "64")
    assert 1 <= gentle.threads() <= 8  # can be made smaller, never larger
    code = "import sys,time; sys.path.insert(0, sys.argv[1]); import gentle, pathlib; gentle.gpu_temp = lambda: 40; "
    code += "gentle.LOCK = pathlib.Path(sys.argv[2]); gentle.begin('a'); print('started', flush=True); time.sleep(float(sys.argv[3]))"
    cmd = [
        sys.executable,
        "-c",
        code,
        str(DIR.parent / "windows_pc"),
        str(tmp_path / "lock"),
    ]
    first = subprocess.Popen([*cmd, "20"], stdout=subprocess.PIPE, text=True)
    try:
        assert first.stdout.readline().strip() == "started"
        second = subprocess.run([*cmd, "0"], capture_output=True, text=True, timeout=20)
        assert second.returncode != 0 and "another heavy job" in second.stderr
    finally:
        first.kill()
        first.wait()
    assert (
        subprocess.run(
            [*cmd, "0"], capture_output=True, text=True, timeout=20
        ).returncode
        == 0
    )  # free again


def test_gpu_temperature_is_read_with_or_without_decimals(monkeypatch):
    from types import SimpleNamespace

    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    for text, want in (("49.02\n", 49), ("61\n", 61), ("[N/A]\n", None)):
        monkeypatch.setattr(
            gentle.subprocess,
            "run",
            lambda *a, _t=text, **k: SimpleNamespace(stdout=_t),
        )
        assert gentle.gpu_temp() == want


def test_bar_and_starcraft_scripts_take_the_limits_only_on_the_owner_pc(monkeypatch):
    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    began = []
    monkeypatch.setattr(gentle, "begin", began.append)
    monkeypatch.setattr(gentle.os, "name", "posix")
    assert (
        gentle.on_owner_pc("games", 8, 3) == 8 and not began
    )  # the cloud machine is not slowed down
    monkeypatch.setattr(gentle.os, "name", "nt")
    assert gentle.on_owner_pc("games", 8, 3) == 3 and began == ["games"]
    monkeypatch.undo()
    for f in ("bar/tune_parallel.py", "bar/bar_match.py", "sc2/commander/final.py", "sc2/commander/gen_data.py",
              "sc2/commander/improve.py"):  # fmt: skip
        assert "gentle.on_owner_pc(" in (DIR.parent / f).read_text(encoding="utf-8"), f


def test_heavy_work_stops_when_the_charger_cannot_keep_up():
    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    assert gentle.unsafe(True, 95) is None and gentle.unsafe(None, None) is None
    assert "not plugged in" in gentle.unsafe(False, 90)
    assert "although" in gentle.unsafe(True, 60)


def _night(tmp_path, **k):
    from types import SimpleNamespace

    o = _load("overnight")
    a = SimpleNamespace(work=tmp_path / "work", hours=1, rest_s=0, worlds=tmp_path, **k)
    return o, o.Night(a)


def test_overnight_goes_on_where_it_stopped_and_obeys_the_stop_file(
    tmp_path, monkeypatch
):
    o, n = _night(tmp_path)
    monkeypatch.setattr(o.gentle, "power", lambda: (True, 95))
    monkeypatch.setattr(o.gentle, "gpu_temp", lambda: 50)
    ran = []
    n.step("record 4", lambda: ran.append(1))
    _, again = _night(tmp_path)  # the PC went off and the same command is started again
    again.step("record 4", lambda: ran.append(2))
    again.step("train 4", lambda: ran.append(3))
    assert ran == [1, 3]
    (tmp_path / "work" / "STOP").write_text("")
    with pytest.raises(Exception, match="STOP"):
        again.ok()


def test_overnight_never_makes_the_final_worlds_and_picks_the_best_honestly(tmp_path):
    o, n = _night(tmp_path)
    with pytest.raises(AssertionError):
        n.worlds((1301, 1302), 1)
    assert o.better(None, {"walks": 30, "share": 0.5})
    assert not o.better(None, {"walks": 8, "share": 1.0})  # too few walks prove nothing
    assert not o.better({"share": 0.70}, {"walks": 40, "share": 0.71})


def test_training_rests_longer_than_it_works(monkeypatch):
    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    now, slept = [0.0], []
    monkeypatch.setattr(gentle.time, "perf_counter", lambda: now[0])
    monkeypatch.setattr(gentle.time, "sleep", slept.append)
    b = gentle.Breather()
    now[0] = 0.4  # a heavy step
    b()
    b()  # nothing done since: only the short minimum
    now[0] = 60.0  # a hiccup must not freeze the training
    b()
    assert slept == [0.8, 0.05, 3.0]


def test_a_warm_gpu_cools_down_properly_before_going_on(monkeypatch):
    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    temps = iter([73, 70, 66, 61])
    slept = []
    monkeypatch.setattr(gentle, "gpu_temp", lambda: next(temps))
    monkeypatch.setattr(gentle.time, "sleep", slept.append)
    gentle.rest()
    assert len(slept) == 3


def test_a_whole_training_saves_its_network_also_after_a_shutdown_in_between(
    tmp_path, monkeypatch
):
    """The first gentle training ran 12 epochs and then crashed while saving (a name used twice)."""
    torch = pytest.importorskip("torch")
    qt = _load("quest_train")
    monkeypatch.setattr(
        qt.gentle, "begin", lambda *a, **k: 2
    )  # no lock: a real training may be running
    monkeypatch.setattr(qt.gentle, "gpu_temp", lambda: None)
    monkeypatch.setattr(qt.time, "sleep", lambda s: None)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    rng = np.random.default_rng(0)
    n, side, data = 48, qt.qn.SIDE, tmp_path / "rec"
    data.mkdir()
    route = np.full((n, 24, 3), 127, np.int8)
    route[:, 0], route[:, 1] = (1, 0, 0), (2, 0, 0)
    for bot in ("b0-0", "b1-0", "b2-0"):
        np.savez(data / f"{bot}.npz", h=rng.integers(-2, 3, (n, side, side)).astype(np.int8),
                 w=np.zeros((n, side, side), np.uint8), s=rng.random((n, qt.qn.N_SCALAR)).astype(np.float32),
                 d=rng.integers(0, 16, n).astype(np.int8), j=np.zeros(n, np.uint8), v=np.zeros(n, np.uint8), r=route)  # fmt: skip
    args = [
        "--data",
        str(data),
        "--out",
        str(tmp_path / "m"),
        "--epochs",
        "2",
        "--batch",
        "32",
    ]
    real, calls = qt.gentle.rest, []

    def power_cut(*a, **k):
        calls.append(1)
        raise KeyboardInterrupt

    monkeypatch.setattr(
        qt.gentle, "rest", power_cut
    )  # called right after an epoch was saved
    with pytest.raises(KeyboardInterrupt):
        qt.main(args)
    assert (tmp_path / "m" / "resume.pt").exists() and not (
        tmp_path / "m" / "walker.pt"
    ).exists()
    monkeypatch.setattr(qt.gentle, "rest", real)
    assert qt.main(args) == 0
    man = json.loads((tmp_path / "m" / "manifest.json").read_text(encoding="utf-8"))
    assert [h["epoch"] for h in man["history"]] == [1, 2] and not (
        tmp_path / "m" / "resume.pt"
    ).exists()
    assert (tmp_path / "m" / "walker.pt").stat().st_size > 1000


def test_the_heat_is_checked_during_an_epoch_too(monkeypatch):
    sys.path.insert(0, str(DIR.parent / "windows_pc"))
    import gentle

    looked = []
    monkeypatch.setattr(gentle, "rest", lambda: looked.append(1))
    monkeypatch.setattr(gentle.time, "sleep", lambda s: None)
    b = gentle.Breather()
    for _ in range(60):
        b()
    assert len(looked) == 12  # every 5 steps
