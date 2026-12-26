"""The practice window's stream and teacher, without the game."""

import importlib.util
import io
import json
import math
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"devtools/veloren/{name}.py")  # fmt: skip
    m = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[name] = m  # dataclasses look their module up
    spec.loader.exec_module(m)
    return m


def test_pictures_are_read_between_other_lines_and_a_cut_one_ends_the_stream():
    pytest.importorskip("numpy")
    env = _load("picture_env")
    meta = {"t": "frame", "tick": 3, "pos": [1, 2, 3], "fwd": [1, 0], "vel": [3, 4, 0], "teacher": [0, 1, 0, 1],
            "dead": False, "bytes": 43200}  # fmt: skip
    line = json.dumps(meta).encode() + b"\n"
    s = io.BytesIO(b"some log line\n" + line + b"\n" * 43200 + line + b"x" * 10)
    f = env.read_frame(s)
    assert f.picture.shape == (90, 160, 3) and f.speed == 5 and f.tick == 3
    assert f.heading == pytest.approx(math.pi / 2)
    assert env.read_frame(s) is None


def test_the_teacher_turns_the_short_way_and_walks_only_when_facing_the_step():
    env = _load("picture_env")

    def act(look, step, up=0.0):
        return env.Teacher().act(env.Frame(None, (0, 0, 0), look, (*step, up, 1.0), 0, False, 0))  # fmt: skip

    right = act(0.0, (1, 0))  # facing +y, the step is towards +x
    assert right.yaw == env.TURN_MAX and not right.w
    ahead = act(0.05, (0, 1))
    assert ahead.w and -0.05 < ahead.yaw < 0 and not ahead.jump
    assert (
        act(math.pi - 0.1, (-0.05, -1)).yaw > 0
    )  # across the +-180 degree line, not all the way round
    assert act(0.0, (0, 1), up=1.0).jump


def test_the_client_channel_stays_offline_and_off_the_real_mouse():
    rs = (ROOT / "devtools/veloren/pilot/pilot.rs").read_text(encoding="utf-8")
    assert re.search(r"is_loopback\(\)\) \{\s*eprintln.*?exit\(2\)", rs, re.S)
    patch = (ROOT / "devtools/veloren/pilot/patch_client.py").read_text(encoding="utf-8")  # fmt: skip
    assert "pub fn grab_cursor" in patch and "return;" in patch


def _lesson():
    import sys

    sys.path[:0] = [str(ROOT / "devtools/veloren"), str(ROOT / "devtools/windows_pc")]
    return _load("picture_lesson")


def test_starts_are_fixed_by_the_seed_and_final_ones_are_not_practice_ones():
    le = _lesson()
    final = le.starts(le.FINAL_SEED, 20)
    assert final == le.starts(le.FINAL_SEED, 20)
    seen = {s for seed in [le.PRACTICE_SEED, *range(1, 12)] for s in le.starts(seed, 20)}  # fmt: skip
    assert not seen & set(final)
    assert all(math.hypot(x, y) <= 4 and abs(o) <= math.radians(40) for x, y, o in final)  # fmt: skip


def test_the_verdict_follows_the_written_rule_and_the_final_is_played_once(tmp_path):
    le = _lesson()

    def ok(net, w, turn):
        return le.verdict({"net": net, "hold W": w, "fixed turn": turn})["passed"]

    assert ok(12, 0, 6) and not ok(11, 0, 0) and not ok(17, 3, 12)
    long = [le.verdict({"net": n, "hold W": w, "fixed turn": 0}, "long")["passed"] for n, w in ((8, 4), (7, 0), (11, 8))]  # fmt: skip
    assert long == [True, False, False]
    assert not set(le.starts(9002, 12)) & {s for seed in (500, 9001, *range(1, 12)) for s in le.starts(seed, 20)}  # fmt: skip
    (tmp_path / "round1.pt").write_bytes(b"x")
    (tmp_path / "route.json").write_text("{}")
    args = ["--work", str(tmp_path)]
    with pytest.raises(SystemExit, match="freeze"):
        le.main(["final", "--route", str(tmp_path / "route.json"), *args])
    assert le.main(["freeze", "--model", "round1.pt", *args]) == 0
    (tmp_path / "round1.pt").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="freeze"):
        le.main(["final", "--route", str(tmp_path / "route.json"), *args])
    (tmp_path / "state.json").write_text('{"final": {"passed": false}}')
    with pytest.raises(SystemExit, match="once"):
        le.main(["final", "--route", str(tmp_path / "route.json"), *args])


def test_a_network_learns_to_turn_towards_a_bright_mark(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    np = pytest.importorskip("numpy")
    le = _lesson()
    monkeypatch.setattr(le.gentle, "Breather", lambda: lambda: 0)
    rng, files = np.random.default_rng(0), []
    for k in range(5):
        keep = []
        for i in range(80):
            p, x = np.zeros((90, 160, 3), np.uint8), int(rng.integers(10, 150))
            p[40:60, x - 8 : x + 8] = 255
            keep.append((p, i, True, False, (x - 80) / 80))
        files.append(tmp_path / f"r0-0{k}.npz")
        le.save_run(files[-1], keep)
    r = le.train(files, tmp_path / "m.pt", epochs=6)
    assert r["last"]["right_side"] > 0.9
    pl = le.NetPlayer(tmp_path / "m.pt")
    p = np.zeros((90, 160, 3), np.uint8)
    p[40:60, 130:146] = 255
    assert pl([p] * 6)[2] > 0.05


def test_our_own_server_knows_the_helper_by_the_id_it_gives_the_name():
    import sys

    sys.path[:0] = [str(ROOT / "devtools/veloren"), str(ROOT / "devtools/windows_pc")]
    q = _load("quest_env")
    text = q.helper_text("looker")
    assert q.player_id("looker") in text and q.player_id("a") != q.player_id("b")
    assert text.count("{") == text.count("}") == 1 and text.count("(") == text.count(")")  # fmt: skip


def test_the_line_teacher_comes_back_to_the_line_and_jumps_when_blocked():
    le = _lesson()
    pe = le.pe
    line = [[0.0, 4.0 * i, 10.0] for i in range(20)]  # a straight way along +y

    def frame(x, y, look, speed=8.0):
        return pe.Frame(None, (x, y, 10.0), look, None, speed, False, 0)

    a = le.LineTeacher(line).act(frame(0, 20, 0.0))
    assert a.w and not a.jump and abs(a.yaw) < 0.01
    assert le.LineTeacher(line).act(frame(5, 20, 0.0)).yaw < -0.1  # right of the line: turn left  # fmt: skip
    x = y = look = 0.0
    x, t = 8.0, le.LineTeacher(line)
    for _ in range(80):  # a simple walker: 0.8 m per picture
        a = t.act(frame(x, y, look))
        look += a.yaw
        x, y = x + a.w * 0.8 * math.sin(look), y + a.w * 0.8 * math.cos(look)
    assert abs(x) < 1 and y > 40
    t = le.LineTeacher(line)
    assert [t.act(frame(0, 20, 0.0, 0.0)).jump for _ in range(6)][-1]


def test_a_covered_picture_hides_only_what_it_should():
    np = pytest.importorskip("numpy")
    le = _lesson()
    seen = []
    pic = np.full((90, 160, 3), 9, np.uint8)
    le.covered(seen.extend)([pic] * 6)
    le.covered(seen.extend, (0, 26, 134, 160))([pic] * 6)
    assert len(seen) == 4 and seen[0].max() == 0 and seen[3][10, 150].max() == 0
    assert seen[3][10, 100].min() == 9 and seen[3][50, 150].min() == 9 and pic.min() == 9  # fmt: skip


def test_a_stuck_teacher_goes_around_once_left_and_once_right():
    le = _lesson()
    t = le.LineTeacher([[0.0, 4.0 * i, 10.0] for i in range(20)])
    f = le.pe.Frame(None, (0, 20, 10.0), 0.0, None, 0.0, False, 0)
    turns = [t.act(f).yaw for _ in range(100)]
    assert max(map(abs, turns[:29])) < 0.01
    assert min(turns) == -le.pe.TURN_MAX and max(turns) == le.pe.TURN_MAX


def test_a_film_says_what_the_network_did_at_every_frame():
    _lesson()
    import picture_film as pf

    ev = pf.events(90, 1.0, [0.0, 0.1, 1.0], [(True, False, 0.0), (True, True, 0.1), (False, False, 0.0)])  # fmt: skip
    assert len(ev) == 90 and ev[0]["hold_w"] is None and ev[31]["hold_w"] is True
    assert ev[40]["jump"] is True and ev[40]["mouse_turn_deg"] == 5.73
    assert ev[62]["hold_w"] is False and ev[89]["hold_w"] is None
    assert pf.FILM_SEED not in (500, *(r[0] for r in pf.le.RULES.values()))


def test_extra_walks_go_where_the_network_failed():
    le = _lesson()
    line = [[0.0, 3.0 * i, 5.0] for i in range(100)]
    stuck = [[1.0, 3.0 * i, 5.0] for i in range(50)] + [[1.0, 148.0, 5.0]] * 30
    strayed = [[0.0, 3.0 * i, 5.0] for i in range(20)] + [[4.0 * i, 60.0, 5.0] for i in range(2, 16)]  # fmt: skip
    spots = le.trouble([stuck, stuck, strayed], line)
    assert len(spots) == 2 and abs(spots[0] - 49) <= 1 and abs(spots[1] - 20) <= 1
    assert le.along(line, 49, -20) == 42 and le.along(line, 49, 40) == 63
    assert le.along(line, 3, -20) == 0 and le.along(line, 98, 40) == 99


def test_a_way_that_comes_back_to_itself_is_refused():
    le = _lesson()
    forward = [[0.0, 3.0 * i, 5.0] for i in range(100)]
    dead_end = forward[:40] + forward[38:20:-1] + [[3.0 * i, 60.0, 5.0] for i in range(1, 30)]  # fmt: skip
    assert not le.comes_back(forward)
    assert le.comes_back(dead_end)


def test_an_interrupted_final_goes_on_and_a_fault_never_helps_us(monkeypatch):
    import contextlib

    le = _lesson()
    rows = [{"player": "net", "start": 0, "arrived": True, "end": "arrived"},
            {"player": "net", "start": 1, "arrived": False, "end": "window gone"},
            {"player": "hold W", "start": 0, "arrived": False, "end": "window gone"}]  # fmt: skip
    played = le.kept(rows)
    assert played == {("net", 0): True, ("net", 1): False}
    opened, walked = [], []

    class W:
        def place(self, p):
            pass

        def run(self, player, seconds, lost_m=None):
            walked.append(player)
            return {"arrived": player == "N", "end": "window gone" if len(walked) == 2 else "x", "s": 1}  # fmt: skip

    @contextlib.contextmanager
    def world(*a, **k):
        opened.append(1)
        yield W()

    monkeypatch.setattr(le, "world", world)
    monkeypatch.setattr(le, "check_pc", lambda: None)
    x = le.Lesson.__new__(le.Lesson)
    x.route, x.work, x.state = {}, None, {"line": [], "teacher_s": 1}
    won = x.test({"net": "N", "hold W": "H"}, 9002, 3, lambda r: None, played=played)
    assert walked == ["H", "H", "N", "H"] and len(opened) == 2
    assert won == {"net": 2, "hold W": 0}
