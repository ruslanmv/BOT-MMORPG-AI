"""The fighter's match control without the game: labels, where fighters are in the picture, keys."""

import importlib
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "xonotic_fighter"


def _env():
    sys.path.insert(0, str(HERE))
    return importlib.import_module("fight_env")


def test_fighters_are_found_in_the_picture_as_enemy_or_ally():
    fe = _env()
    text = (
        "BM 12.5 1 0 5 100 '0 0 0' '0 90 0' '0 0 0' 40 10 2 1\n"
        "BO 2 5 0 '0 400 0' '-16 -16 -24' '16 16 45' 1\n"
        "BO 3 14 0 '200 400 0' '-16 -16 -24' '16 16 45' 1\n"
        "BO 4 14 0 '0 -400 0' '-16 -16 -24' '16 16 45' 0\n"
    )
    me, others = fe.parse(text)
    assert (me.hurt_enemies, me.hurt_allies, me.kills, me.team_kills) == (40, 10, 2, 1)
    assert [o.ally for o in others] == [True, False, False]
    left, _, right, _ = others[0].box
    assert abs((left + right) / 2 - 0.5) < 0.01  # straight ahead
    assert (
        others[1].box[0] > 0.55
    )  # looking north, a fighter in the east is on the right
    assert others[2].box is None  # behind us


def test_looking_down_moves_fighters_up_in_the_picture():
    fe = _env()
    assert (
        fe.project((0, 0, 0), 20, 0, (300, 0, 0))[1]
        < fe.project((0, 0, 0), 0, 0, (300, 0, 0))[1]
    )


def test_keys_are_sent_once_and_let_go():
    fe = _env()
    m = fe.Match.__new__(fe.Match)
    m.held, m.factor, m.acting, sent = {}, 1.0, threading.Lock(), []
    m.console = lambda *c, **k: sent.append(c)
    m.act(forward=True, fire=True, yaw=30)
    m.act(forward=True)
    assert "+forward" in sent[0] and "+fire" in sent[0] and "cl_yawspeed -30.0" in sent[0]  # fmt: skip
    assert "-fire" in sent[1] and "+forward" not in sent[1]


def test_the_rule_turns_to_enemies_and_never_shoots_through_an_ally():
    _env()
    fr = importlib.import_module("fighter")
    p = fr.Fighter()
    right = p.act([fr.Seen(False, 0.8, 0.5, 0.2)], 1.0)
    assert right.yaw > 0 and not right.fire
    enemy = fr.Seen(False, 0.5, 0.5, 0.2)
    assert p.act([enemy], 1.1).fire
    assert not p.act([enemy, fr.Seen(True, 0.52, 0.5, 0.3)], 1.2).fire
    assert not p.act([fr.Seen(True, 0.5, 0.5, 0.3)], 1.3).fire  # allies alone: nothing
    walk = p.act([], 2.0)
    assert walk.forward and not walk.fire
    acts = [p.act([], 2.1 + i / 10, change=0.0) for i in range(10)]
    stuck = next(a for a in acts if a.back)
    assert stuck.back and abs(stuck.yaw) > 100  # a wall: go back and turn


def test_the_picture_angles_fit_the_match_settings():
    import math

    fe, fr = _env(), importlib.import_module("fighter")
    assert abs(2 * math.degrees(math.atan(fe.TAN_X)) - fr.DEG_X) < 0.5
    assert abs(2 * math.degrees(math.atan(fe.TAN_Y)) - fr.DEG_Y) < 0.5


def test_squares_give_back_the_fighters_they_were_made_from():
    import pytest

    np = pytest.importorskip("numpy")
    _env()
    ey = importlib.import_module("eyes")
    boxes = [[0, 0.2, 0.3, 0.3, 0.7], [1, 0.7, 0.45, 0.74, 0.6], [0, 0.5, 0.5, 0.503, 0.51]]  # fmt: skip
    kind, tall = ey.target(boxes)
    hot = np.stack([(kind == k).astype(float) for k in range(3)])
    seen = sorted(ey.fighters(hot, tall), key=lambda s: s.x)
    assert [s.ally for s in seen] == [False, True]  # the tiny one is not asked for
    assert abs(seen[0].x - 0.25) < 0.02 and abs(seen[0].y - 0.5) < 0.03
    assert abs(seen[1].x - 0.72) < 0.02 and abs(seen[0].size - 0.4) < 0.01


def test_the_score_counts_the_wrong_side():
    import pytest

    pytest.importorskip("numpy")
    _env()
    ey, fr = importlib.import_module("eyes"), importlib.import_module("fighter")
    boxes = [[[0, 0.4, 0.3, 0.6, 0.7]], [[1, 0.4, 0.3, 0.6, 0.7]], []]
    r = ey.score(lambda p: [fr.Seen(False, 0.5, 0.5, 0.4)], [0, 1, 2], boxes)
    assert r["enemies_found"] == [1, 1] and r["allies_found"] == [0, 1]
    assert r["wrong_side"] == 1 and r["nothing_there"] == 1


def test_the_final_rule_is_the_written_one():
    _env()
    pl = importlib.import_module("play")

    def rows(ai, walker, ally=0):
        out = []
        for i in range(20):
            for p, k in (("ai", ai[i]), ("spin", 0), ("walker", walker[i])):
                out.append({"map": pl.FINAL_MAPS[i % 4], "game": i // 4, "player": p, "kills": k, "deaths": 1,
                            "hurt_enemies": 90, "hurt_allies": ally if p == "ai" else 90})  # fmt: skip
        return out

    assert pl.verdict(rows([4] * 20, [2] * 20))["passed"]
    assert not pl.verdict(rows([3] * 20, [2] * 20))["passed"]  # not twice as many
    assert not pl.verdict(rows([20] * 13 + [0] * 7, [1] * 20))["passed"]  # ahead in 13
    assert not pl.verdict(rows([4] * 20, [2] * 20, ally=20))["passed"]  # hurts allies
    assert not pl.verdict(rows([4] * 20, [2] * 20)[:57])["passed"]  # a match is missing


def test_joining_sends_one_command_at_a_time(monkeypatch):
    """The game drops the second of two quick commands: with both in one go our player never joined."""
    import types

    import pytest

    fe = _env()
    m = fe.Match.__new__(fe.Match)
    m.team, m.game, sent = "blue", types.SimpleNamespace(poll=lambda: None), []
    state = {"team": 0, "playing": False, "t": 0.0}

    def console(*commands, answer=False):
        sent.append([c for c in commands if c.startswith("cmd ")])
        for c in sent[-1][:1]:
            if c == "cmd selectteam blue":
                state["team"] = 14
            elif c == "cmd join":
                state["playing"] = True

    def labels():
        state["t"] += 1
        others = [types.SimpleNamespace(ally=i < 2) for i in range(5)]
        return types.SimpleNamespace(team=state["team"], playing=state["playing"], time=state["t"]), others  # fmt: skip

    def joined(*a, **k):
        raise KeyboardInterrupt  # in the match: the filming would start now

    m.console, m.labels = console, labels
    monkeypatch.setattr(fe.time, "sleep", lambda s: None)
    monkeypatch.setattr(fe.subprocess, "Popen", joined)
    m.fps, m.log, m.side = 10, None, 3
    with pytest.raises(KeyboardInterrupt):
        m._join()
    assert [c for c in sent if c] == [["cmd selectteam blue"], ["cmd join"]]


def test_pictures_taken_while_turning_are_left_out():
    import types

    _env()
    rec = importlib.import_module("record")

    def at(yaw, pitch=0.0):
        return types.SimpleNamespace(yaw=yaw, pitch=pitch)

    assert rec.steady(at(10), at(11)) and rec.steady(at(-179.5), at(179.5))
    assert not rec.steady(at(10), at(18)) and not rec.steady(at(0), at(0, 5))


def test_the_aim_keeps_up_with_a_running_enemy_despite_the_delay():
    """Pictures are a tenth of a second old, ten a second; with aiming only at the last place it stayed 4-5 degrees behind."""
    _env()
    fr = importlib.import_module("fighter")
    for speed in (30.0, -60.0, 0.0):
        for age in (0.03, 0.08, 0.13):  # seconds between the picture and the answer
            p, view, off, shots, views = fr.Fighter(), 0.0, [], 0, []
            a = fr.Act()
            for ms in range(0, 6000, 10):
                views.append((15 + speed * ms / 1000) - view)
                if ms % 100 == 0:
                    dx = views[max(0, len(views) - 1 - round(age * 100))]
                    a = p.act([fr.Seen(False, 0.5 + dx / fr.DEG_X, 0.5, 0.25)], ms / 1000)  # fmt: skip
                view += a.yaw * 0.01
                if ms > 2500:
                    off.append(abs(views[-1]))
                    shots += a.fire
            assert max(off) < 2.5, (speed, age, max(off))
            assert shots > 200, (speed, age, shots)


def test_varied_pictures_keep_their_boxes_on_the_fighter():
    import pytest

    np = pytest.importorskip("numpy")
    _env()
    ey, rng = importlib.import_module("eyes"), np.random.default_rng(0)
    pic = np.zeros((180, 320, 3), np.uint8)
    pic[60:120, 150:180] = (200, 0, 0)
    seen = colours = 0
    for _ in range(60):
        p, b = ey.vary(pic, [[0, 150 / 320, 60 / 180, 180 / 320, 120 / 180]], rng)
        colours += int(p[:, :, 2].max() > 0)
        for _, left, top, right, bottom in b:
            seen += 1
            cut = p[
                round(top * 180) : round(bottom * 180),
                round(left * 320) : round(right * 320),
            ]
            assert (cut.max(2) > 0).mean() > 0.9
            assert (p.max(2) > 0).sum() <= cut.shape[0] * cut.shape[1] * 1.1
    assert seen > 40 and 10 < colours < 50


def test_the_training_runs_through_and_the_eyes_load(tmp_path, monkeypatch):
    """Only that every step works on drawn pictures; how well the eyes see is measured on unseen arenas (eyes.py check)."""
    import json
    import types

    import pytest

    np = pytest.importorskip("numpy")
    pytest.importorskip("torch")
    _env()
    ey, rng = importlib.import_module("eyes"), np.random.default_rng(1)
    pics, boxes = np.full((96, 180, 320, 3), 60, np.uint8), []
    for i in range(96):
        ours, x, ally = int(rng.integers(2)) * 2, int(rng.integers(20, 270)), i % 2
        pics[i, 140:, 180:230, ours] = 220
        if i % 4:
            pics[i, 60:120, x : x + 28, ours if ally else 2 - ours] = 230
        boxes.append([[ally, x / 320, 1 / 3, (x + 28) / 320, 2 / 3]] if i % 4 else [])
    np.savez_compressed(
        tmp_path / "a.npz", pictures=pics, labels=np.array(json.dumps(boxes))
    )
    monkeypatch.setattr(ey.gentle, "begin", lambda *a: None)
    monkeypatch.setattr(ey.gentle, "power", lambda: (100, 2))
    monkeypatch.setattr(ey.gentle, "unsafe", lambda *a: None)
    monkeypatch.setattr(ey.gentle, "Breather", lambda: lambda: None)
    ey.train(types.SimpleNamespace(data=tmp_path, out=tmp_path, epochs=2))
    assert isinstance(ey.Eyes(tmp_path / "eyes.pt", "cpu")(pics[0]), list)


def test_no_label_call_has_more_than_eight_values():
    """The game's language drops the ninth value silently: damage and kills were always 0 because of it."""
    import re

    _env()
    bl = importlib.import_module("build_labels")
    calls = re.findall(r"sprintf\((.*?)\)\);", bl.COMMAND, re.S)
    assert len(calls) == 3
    for call in calls:
        depth = values = 0
        quoted = False
        for ch in call:
            quoted ^= ch == '"'
            depth += 0 if quoted else (ch == "(") - (ch == ")")
            values += ch == "," and depth == 0 and not quoted
        assert values + 1 <= 8, call
        assert len(re.findall(r"%[a-z]", call)) == values


def test_keys_are_let_go_when_the_player_stops_answering():
    import socket
    import time

    fe = _env()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as game:
        game.bind(("127.0.0.1", 0))
        game.settimeout(2)
        m = fe.Match.__new__(fe.Match)
        m.port, m.secret, m.held, m.factor = game.getsockname()[1], "x", {}, 1.0
        m.acting, m.moving, m.acted, m.closed, m.expired = threading.Lock(), False, 0.0, False, 0  # fmt: skip
        m.console = lambda *c, **k: None
        t = threading.Thread(target=m._let_go, daemon=True)
        t.start()
        m.act(yaw=30, fire=True, forward=True)
        time.sleep(0.15)
        assert m.expired == 0  # still fresh
        said = [game.recv(500).decode("latin1") for _ in range(8)]
        m.closed = True
        t.join(2)
    assert m.expired == 1 and not m.held.get("fire")
    assert any("-fire" in x for x in said) and any("cl_yawspeed 0" in x for x in said)


def test_every_side_and_arena_comes_equally_often():
    _env()
    pl = importlib.import_module("play")
    s = pl.schedule(pl.FINAL_MAPS, 5)
    assert len(s) == 20 and sum(side == "red" for _, _, side in s) == 10
    for arena in pl.FINAL_MAPS:
        sides = [side for _, a, side in s if a == arena]
        assert len(sides) == 5 and 2 <= sides.count("red") <= 3


def test_the_turning_is_measured_right_although_the_safety_timer_lets_go(monkeypatch):
    import types

    fe = _env()
    now = [0.0]
    m = fe.Match.__new__(fe.Match)
    view = {"yaw": 0.0, "speed": 0.0, "given": 0.0}

    def go(
        seconds,
    ):  # the game turns twice as fast as told and the timer stops it after HOLD seconds
        for _ in range(round(seconds * 200)):
            now[0] += 0.005
            if now[0] - view["given"] < fe.HOLD:
                view["yaw"] -= view["speed"] * 0.005

    def act(yaw=0.0, **_):
        view.update(speed=2 * yaw / m.factor, given=now[0])

    clock = types.SimpleNamespace(time=lambda: now[0], sleep=go, perf_counter=lambda: now[0])  # fmt: skip
    monkeypatch.setattr(fe, "time", clock)
    m.factor, m.act = 1.0, act
    m.labels = lambda: (types.SimpleNamespace(yaw=view["yaw"], dead=False), [])
    m.set_turning()
    assert abs(m.factor - 2) < 0.1
    m.labels = lambda: (types.SimpleNamespace(yaw=0.0, dead=False), [])
    import pytest

    with pytest.raises(RuntimeError, match="turn"):
        m.set_turning()


def test_the_report_adds_up_every_player(tmp_path):
    _env()
    rp = importlib.import_module("report")
    row = {"player": "cnn", "minutes": 1.5, "kills": 3, "deaths": 2, "team_kills": 0, "hurt_enemies": 90, "hurt_allies": 10,
           "answer_ms": [2.0, 3.0], "keys_let_go": 0}  # fmt: skip
    (t,) = rp.table([row, {**row, "kills": 0, "answer_ms": [4.0, 9.0]}])
    assert (t["kills"], t["deaths"], t["kills_a_minute"]) == (3, 4, 1.0)
    assert t["damage_on_allies"] == 0.1 and t["answer_ms_p95_worst"] == 9.0


def test_the_film_knows_what_was_seen_at_every_frame():
    import pytest

    np = pytest.importorskip("numpy")
    _env()
    fi = importlib.import_module("film")
    lines = fi.events(120, 0.5, [0.0, 0.1, 0.2], ["a", "b", "c"], 60)
    assert [x["frame"] for x in lines] == list(range(120))
    assert lines[29]["answer"] is None and lines[31]["answer"] == "a"
    assert lines[37]["answer"] == "b" and lines[50]["answer"] == "c" and lines[60]["answer"] is None  # fmt: skip
    film = np.random.default_rng(0).integers(0, 255, (300, 45, 80)).astype(np.uint8)
    times = [i * 0.1 for i in range(20)]
    small = [film[42 + round(t * 60)].astype(np.float32) for t in times]
    assert fi.match_pictures(film, times, small, 60) == 42 / 60
    assert fi.grey(np.full((180, 320, 3), 100, np.uint8)).shape == (45, 80)


def test_a_fresh_answer_never_uses_a_picture_that_was_already_waiting():
    import time

    fe = _env()
    for fresh, wanted in ((False, "waiting"), (True, "next")):
        m = fe.Match.__new__(fe.Match)
        m.fps, m.due, m.n, m.stamp, m.fresh = 15, 0.0, 0, 0.0, fresh
        m.newest = ("waiting", 1, time.perf_counter() - 0.015)

        def arrives():
            m.newest = ("next", 2, time.perf_counter())

        timer = threading.Timer(0.15, arrives)
        timer.start()
        assert m.picture() == wanted
        timer.join()


def test_quick_answers_are_only_for_the_player_they_were_measured_with(monkeypatch):
    _env()
    play, asked = importlib.import_module("play"), []
    monkeypatch.setattr(play, "New", lambda *a: asked.append(a[2:]))
    for player in ("cnn", "memory"):
        play.make(player, {player: "x"}, 1, None, True)
    play.make("cnn", {"cnn": "x"}, 1)
    assert asked == [(False, {}, True), (True, {}, False), (False, {}, False)]


def test_with_nobody_to_fight_it_walks_after_a_far_ally_only_when_switched_on():
    sys.path.insert(0, str(HERE))
    fr = importlib.import_module("fighter")
    far = [fr.Seen(True, 0.8, 0.5, 0.1)]
    off, on = fr.Sharp(1), fr.Sharp(1)
    on.FOLLOW = True
    a, plain = on.act(far, 1.0), off.act(far, 1.0)
    assert a.forward and a.yaw > 0 and not a.fire  # the ally is on the right
    assert plain.yaw != a.yaw  # without the switch it only looks around now and then
    near = [fr.Seen(True, 0.8, 0.5, 0.5)]
    on2 = fr.Sharp(1)
    on2.FOLLOW = True
    assert on2.act(near, 1.0).yaw == fr.Sharp(1).act(near, 1.0).yaw
