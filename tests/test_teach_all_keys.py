"""Teach it to play, "all my keys + mouse" (docs/teach-to-play.md, docs/mmorpg-production-review.md): what a recording
keeps and what it never keeps, how chances become key presses, training in its own process, and the player's library."""

from __future__ import annotations

import json
import os
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training import dataset as ds
from bot_mmorpg.plugins.ai_training import key_policy as kp
from bot_mmorpg.plugins.gameplay import game_window as gw
from bot_mmorpg.plugins.gameplay import inputs as inp
from bot_mmorpg.plugins.gameplay import run_mine as rm
from bot_mmorpg.plugins.gameplay import teach_library as lib
from bot_mmorpg.plugins.gameplay import teach_me as tm

WIN = gw.Window(7, "My MMO", "GameClass", (100, 50, 1380, 770))


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)


class Seat:
    """A game and a player in one: ``script(i)`` gives (front, Look) for moment i; the picture shows i."""

    alive = True

    def __init__(self, script):
        self.script, self.i, self.why = script, 0, ""
        self.trouble = None

    def take(self):
        look = self.script(self.i)[1]
        self.i += 1
        return look

    def look(self):
        if not self.script(self.i)[0]:
            self.why = "your game window is not in front"
            return None
        self.why = ""
        img = np.zeros((90, 160, 3), np.uint8)
        img[:, :, 0], img[:, :, 1] = self.i % 256, self.i // 256
        return gw.View(img, WIN)

    def problem(self):
        return self.trouble


def _record(tmp_path, script, seconds=20.0, seat=None, **kw):
    seat, clock, notes = seat or Seat(script), Clock(), []

    def writer(classes):
        return ds.DatasetWriter(tmp_path / "premium" / "datasets", "me-my-mmo-20261225-100000", purpose="t",
                                game_id="custom", platform_id="steam_pc", label_classes=classes, source="t")  # fmt: skip

    n, counts = tm.record(writer_factory=writer, source=seat, watcher=seat, seconds=seconds, layout="mmorpg",
                          sleep=clock.sleep, clock=clock.now, note=lambda **k: notes.append(k), **kw)  # fmt: skip
    return n, counts, notes


def _rows(tmp_path):
    """Every kept moment: (which picture, {keys on}, {new presses})."""
    root = tmp_path / "premium" / "datasets"
    m = ds.load_manifest(root, "me-my-mmo-20261225-100000")
    names, out = m["mmorpg_actions"]["actions"], []
    for e in m["episodes"]:
        frames, _, _ = ds.load_episode(root, m["dataset_id"], e)
        z = np.load(root / m["dataset_id"] / e["meta"]["actions_file"])
        for f, on, new in zip(frames, z["actions"], z["presses"]):
            i = int(f[0, 0, 0]) + 256 * int(f[0, 0, 1])
            out.append((i, {names[k] for k in np.flatnonzero(on)}, {names[k] for k in np.flatnonzero(new)}))  # fmt: skip
    return out


# --------------------------------------------------------------------------- recording


def test_a_picture_is_stored_with_what_you_did_right_after_it(tmp_path):
    """Regression: pictures were paired with the keys pressed before them, so the AI saw the result, not the cause."""
    hit = {30, 60, 90}  # "1" is pressed after the player saw picture 30, 60, 90

    def script(i):
        return True, inp.Look(keys={"1"}, typed=["1"]) if i in hit else inp.Look()

    _record(tmp_path, script)
    assert {i for i, on, _ in _rows(tmp_path) if "1" in on} == hit


def test_any_key_can_be_taught_and_chat_keys_never(tmp_path):
    look = inp.Look(
        keys={"W", "F7", "Num+", "Q", "Enter"}, typed=["F7"], buttons={"right"}
    )
    n, _, notes = _record(
        tmp_path, lambda i: (True, look if i % 40 < 10 else inp.Look(keys={"W"}))
    )
    on = set().union(*(o for _, o, _ in _rows(tmp_path)))
    assert {"W", "F7", "Q", "RMB"} <= on and "Enter" not in on
    assert any("keys" in k for k in notes)  # the screen shows which keys were seen


def test_other_windows_are_never_recorded(tmp_path):
    """The player leaves the game (Alt+Tab, types a password elsewhere) and comes back."""

    def script(i):
        away = 60 <= i < 110
        return not away, inp.Look(keys={"P"}, typed=["P"]) if away else inp.Look(
            keys={"W"}
        )

    n, _, notes = _record(tmp_path, script, seconds=15)
    rows = _rows(tmp_path)
    assert not any("P" in on for _, on, _ in rows)
    assert not any(
        57 <= i < 110 for i, _, _ in rows
    )  # nor the last moments before leaving
    assert {"paused": "your game window is not in front"} in notes
    root = tmp_path / "premium" / "datasets"
    segments = [
        e["meta"]["segment"]
        for e in ds.load_manifest(root, "me-my-mmo-20261225-100000")["episodes"]
    ]
    assert (
        len(set(segments)) == 2
    )  # pictures before and after the break are not neighbours


def test_what_you_type_in_the_chat_is_never_saved(tmp_path):
    text = "mypasswordissecret"

    def script(i):
        if i == 40:
            return True, inp.Look(keys={"Enter"}, typed=["Enter"])
        if 42 <= i < 42 + len(text):
            c = text[i - 42].upper()
            return True, inp.Look(keys={c}, typed=[c])
        if i == 62:
            return True, inp.Look(keys={"Enter"}, typed=["Enter"])
        return True, inp.Look(keys={"W"})

    _record(tmp_path, script)
    typed = set().union(*(new for _, _, new in _rows(tmp_path)))
    assert not typed & set("MYPASORDIECRT")


def test_a_fight_is_not_a_chat(tmp_path):
    """Many different skill keys in a row while walking: that is playing, all of it is kept."""
    keys = ["1", "2", "3", "Q", "E", "R", "F", "T", "G"]

    def script(i):
        k = keys[(i // 4) % len(keys)]
        return True, inp.Look(keys={"W", k}, typed=[k] if i % 4 == 0 else [])

    n, _, _ = _record(tmp_path, script)
    assert n > 150
    assert set(keys) <= set().union(*(new for _, _, new in _rows(tmp_path)))


def test_a_recording_that_ends_badly_keeps_what_was_played(tmp_path):
    def script(i):
        if i == 130:
            raise OSError("the PC had a bad day")
        return True, inp.Look(keys={"W"})

    with pytest.raises(OSError):
        _record(tmp_path, script)
    assert len(_rows(tmp_path)) >= 100  # written while playing, a few seconds at a time


def test_a_black_picture_is_said_at_once_and_a_quiet_moment_is_only_a_pause(tmp_path):
    seat = Seat(lambda i: (True, inp.Look(keys={"W"})))
    seat.alive, seat.trouble = False, "The picture is black."
    with pytest.raises(RuntimeError, match="black"):
        _record(tmp_path, None, seat=seat)
    seat = Seat(lambda i: (True, inp.Look(keys={"W"})))
    seat.take_ = seat.take

    def take():
        seat.trouble = "frozen" if 50 <= seat.i < 80 else None
        return seat.take_()

    seat.take = take
    n, _, notes = _record(tmp_path, None, seat=seat, seconds=15)
    assert n > 100 and {"paused": "nothing moves in your game"} in notes


def test_the_right_window_is_found_again():
    saved = {"title": "Elder Tale - Amberfall (60 fps)", "class": "GameClass"}
    size = (0, 0, 800, 600)
    # numbers in the title change all the time, and so do names of places and characters
    assert gw.same_game(
        gw.Window(1, "Elder Tale - Amberfall (58 fps)", "GameClass", size), saved
    )
    same = gw.Window(1, "Elder Tale - Blackstone (58 fps)", "GameClass", size)
    assert gw.same_game(same, saved)
    assert not gw.same_game(
        gw.Window(1, "Elder Tale - Blackstone", "Other", size), saved
    )
    assert not gw.same_game(gw.Window(1, "Space Miner", "GameClass", size), saved)
    assert not gw.same_game(gw.Window(2, "Notepad", "Notepad", (0, 0, 800, 600)), saved)
    typed = {"title": "elder tale", "contains": "yes"}
    assert gw.same_game(same, typed)
    guide = gw.Window(
        3, "Elder Tale wiki - Mozilla Firefox", "MozillaWindowClass", (0, 0, 800, 600)
    )
    assert not gw.same_game(
        guide, typed
    )  # a browser page about the game is not the game


def test_raw_input_reads_every_key_by_its_place():
    """What Windows sends for a key press (RAWINPUT, 64 bit): the letter doesn't depend on the keyboard's language."""
    p = struct.calcsize("P")

    def key(scan, flags=0, extra=0):
        head = struct.pack("<II", 1, 24 + 2 * p) + b"\0" * (2 * p)
        return head + struct.pack("<HHHHII", scan, flags, 0, 0, 0x100, extra) + b"\0" * 8  # fmt: skip

    assert inp.parse_raw(key(0x11)) == [("key", "W", True, False)]
    assert inp.parse_raw(key(0x11, flags=1)) == [("key", "W", False, False)]  # let go
    assert inp.parse_raw(key(0x48, flags=2)) == [
        ("key", "Up", True, False)
    ]  # E0: the arrow, not Num8
    assert inp.parse_raw(key(0x48)) == [("key", "Num8", True, False)]
    ours = inp.parse_raw(key(0x11, extra=inp.OUR_MARK))
    assert ours == [
        ("key", "W", True, True)
    ]  # pressed by our own AI, not by the player


# --------------------------------------------------------------------------- decisions


def test_a_tapped_key_is_pressed_as_often_as_the_player_would():
    """Regression: a skill used every 2 seconds never gets "more likely than not", so 0.5 never pressed it."""
    p = np.tile(
        np.r_[np.full(10, 0.001), np.full(5, 0.2), np.full(5, 0.001)], 30
    )  # 1 press per 2 s, 5 moments wide
    d = kp.Decider(["1"], {"1": {"kind": "tap", "thr": 0.5, "on": 0.02, "gain": 1.0}})
    taps = [i for i, x in enumerate(p) if d.step([x])[1]]
    assert len(taps) == 30 and all(10 <= t % 20 < 15 for t in taps)


def test_a_held_key_does_not_flicker():
    d = kp.Decider(["W"], {"W": {"kind": "hold", "thr": 0.5, "on": 0.5, "off": 0.3}})
    seen = ["W" in d.step([x])[0] for x in (0.4, 0.6, 0.45, 0.35, 0.5, 0.2, 0.4)]
    assert seen == [False, True, True, True, True, False, False]


def test_one_button_can_be_clicked_and_held():
    """Right click attacks, holding the right button turns the camera: two things to learn."""
    n = 400
    held, new = np.zeros(n, np.uint8), np.zeros(n, np.uint8)
    for a in range(0, n, 40):
        held[a : a + 1], new[a] = 1, 1  # a click
        held[a + 10 : a + 30], new[a + 10] = 1, 1  # turning for two seconds
    runs = [(0, n)]
    assert kp.uses("RMB", held, new, runs, 5, 20) == [
        ("RMB", "tap"),
        ("RMB:hold", "hold"),
    ]
    long, short, n_long, n_short = kp.split_use(held, new, runs)
    assert (n_long, n_short) == (10, 10) and long.sum() == 200 and short.sum() == 10
    still, turning = np.zeros(n), np.zeros(n)
    turning[::40] = (
        60  # the "clicks" above, but with the mouse moving: short turns of the camera
    )
    assert kp.uses("RMB", held, new, runs, 5, 20, still) == [
        ("RMB", "tap"),
        ("RMB:hold", "hold"),
    ]
    assert kp.uses("RMB", held, new, runs, 5, 20, turning) == [("RMB", "hold")]
    spam = np.ones(n, np.uint8)  # one key tapped again and again, ten times a second
    assert kp.uses("1", spam, spam, runs, 5, 20) == [("1", "tap")]
    assert (
        kp.uses("G", np.r_[1, np.zeros(n - 1)], np.r_[1, np.zeros(n - 1)], runs, 5, 20)
        == []
    )


def test_pointing_beats_one_fixed_place():
    from bot_mmorpg.plugins.ai_training import aim_net

    xy = np.array([[0.1, 0.2], [0.9, 0.7], [0.5, 0.5]])
    scores = np.zeros((3, aim_net.CELLS))
    scores[np.arange(3), aim_net.cells(xy)] = 9
    assert np.abs(aim_net.point(scores) - xy).max() < 0.06
    r = aim_net.report(scores, xy, (0.5, 0.5))
    assert r["right_place"] == 1.0 and r["always_same_place"] < 0.5


# --------------------------------------------------------------------------- playing


class Hands:
    def __init__(self):
        self.log = []

    def __getattr__(self, kind):
        return lambda *a: self.log.append((kind, *a))


def _step(player, now=0.0, **d):
    player.step(
        {"hold": set(), "tap": [], "move": (0, 0), "at": (0.5, 0.5), **d}, WIN, now
    )


def test_clicks_go_where_the_ai_points_and_taps_last_a_moment():
    h = Hands()
    p = rm.KeysPlayer(h, cursor=lambda: (0, 0, True))
    _step(p, tap=["LMB"], at=(0.25, 0.5))
    assert h.log == [("cursor", 100 + 320, 50 + 360), ("button", "left", True)]
    p.hands.tick(0.03)
    assert ("button", "left", False) not in h.log  # still down: games miss a 0 ms click
    p.hands.tick(0.07)
    assert h.log[-1] == ("button", "left", False)


def test_the_camera_turns_while_the_right_button_is_down():
    h = Hands()
    p = rm.KeysPlayer(
        h, cursor=lambda: (0, 0, True)
    )  # a game that keeps showing the cursor
    _step(p, hold={"RMB"}, move=(40, 0))
    _step(p, 0.1, hold={"RMB"}, move=(40, 0))
    assert ("move", 40, 0) in h.log


def test_alt_never_leaves_the_game():
    h = Hands()
    p = rm.KeysPlayer(h, cursor=lambda: (0, 0, False))
    _step(p, hold={"Alt"}, tap=["Tab", "F4", "1"])
    pressed = {x[1] for x in h.log if x[0] == "key"}
    assert pressed == {"Alt", "1"}


class Brain:
    keys = ["W", "F9"]
    resets = 0

    def decide(self, img):
        return {"hold": {"W"}, "tap": [], "move": (0, 0), "at": (0.5, 0.5)}

    __call__ = decide

    def reset(self):
        self.resets += 1


class Watch:
    def __init__(self, script):
        self.script, self.i = script, 0

    def take(self):
        self.i += 1
        return self.script(self.i)

    def stop(self):
        pass


def _bundle(tmp_path, name="run1", dataset="me-my-mmo-20261225-100000"):
    b = tmp_path / "premium" / "mmorpg_runs" / name
    b.mkdir(parents=True)
    man = {"task_id": "mmorpg_imitation", "label_schema": {"type": "multi_head", "classes": []}, "dataset_id": dataset,
           "game": "My MMO", "exported_at": 5.0, "metrics": {"actions": {"micro_f1": 0.8}, "keys": {"W": {"f1": 1}}},
           "baseline_metrics": {"actions": {"micro_f1": 0.3}}, "play": {"policy": {"W": {"kind": "hold"}, "G": None}},
           "window": {"title": "My MMO"}}  # fmt: skip
    (b / "student_manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return "mmo:" + name


def _play(
    tmp_path,
    watch,
    practice=False,
    ok=True,
    unstuck=False,
    brain=None,
    picture=None,
    potion=False,
):
    h, clock = Hands(), Clock()

    class Screen:
        def read(self):
            return np.zeros((90, 160, 3), np.uint8) if picture is None else picture

    r = rm.RunMine(tmp_path, source_factory=Screen, foreground=lambda: "My MMO", model_factory=lambda b: brain or Brain(),
                   sleep=clock.sleep, clock=clock.now, watcher_factory=lambda: Watch(watch), sender_factory=lambda: h)  # fmt: skip
    r.start(_bundle(tmp_path), "", 0.5, ok, practice, unstuck, potion)
    r._thread.join(timeout=20)
    return r.status(), h.log


def test_touch_your_keys_and_the_ai_lets_go(tmp_path):
    human = inp.Look(keys={"S"}, typed=["S"], human_keys={"S"})
    st, log = _play(tmp_path, lambda i: human if i == 50 else inp.Look())
    ups = [i for i, x in enumerate(log) if x == ("key", "W", False)]
    downs = [i for i, x in enumerate(log) if x == ("key", "W", True)]
    assert (
        len(downs) == 2 and len(ups) >= 2 and log[-1] == ("key", "W", False)
    )  # let go, went on, let go at the end
    assert st["state"] == "stopped" and st["why"] == "time limit reached"


def test_the_summary_counts_who_played(tmp_path):
    human = inp.Look(keys={"S"}, typed=["S"], human_keys={"S"})
    st, _ = _play(tmp_path, lambda i: human if i in (50, 150) else inp.Look())
    s = st["summary"]
    assert s["takeovers"] == 2 and 3 <= s["you_s"] <= 5  # two seconds each
    assert 28 <= s["ai_s"] + s["you_s"] <= 31 and s["away_s"] == 0  # half a minute
    assert (
        s["stuck"] is None and s["potions"] is None
    )  # switched off: not "never stuck"


def test_the_stop_key_stops_and_is_never_a_key_the_ai_uses(tmp_path):
    def watch(i):
        return inp.Look(typed=["F10"], human_keys={"F10"}) if i == 20 else inp.Look()

    st, log = _play(tmp_path, watch)
    assert (
        st["stop_key"] == "F10" and st["why"] == "you pressed F10"
    )  # F9 is one of this AI's own keys
    assert log[-1] == ("key", "W", False)


def test_get_unstuck_only_when_switched_on(tmp_path):
    """The picture never changes while W is held: that is a wall."""
    brain = Brain()
    brain.keys = ["A", "D", "S", "W"]
    st, log = _play(tmp_path / "off", lambda i: inp.Look(), brain=brain)
    assert ("key", "S", True) not in log and "stuck_times" not in st
    st, log = _play(tmp_path / "on", lambda i: inp.Look(), unstuck=True, brain=brain)
    assert ("key", "S", True) in log and st["stuck_times"] == 1
    downs = {x[1] for x in log if x[0] == "key" and x[2]}
    assert all(("key", k, False) in log for k in downs)  # everything let go


def test_potion_key_is_pressed_when_health_is_low(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    from test_health_bar import BOX, game

    from bot_mmorpg.plugins.gameplay import health_bar as hb

    with pytest.raises(ValueError):
        _play(tmp_path / "none", lambda i: inp.Look(), potion=True)  # bar not shown yet
    for name, share, want in (("low", 0.3, True), ("fine", 0.9, False)):
        root = tmp_path / name
        bar = {**hb.learn(game(1.0), BOX), "key": "5", "at": 0.5}
        hb.save(root, "My MMO", bar)
        st, log = _play(root, lambda i: inp.Look(), potion=True, picture=game(share))
        assert (("key", "5", True) in log) is want and bool(st["potions"]) is want
        assert log.count(("key", "5", True)) == log.count(("key", "5", False))
        assert abs(st["health"] - share) < 0.03


def test_practice_presses_nothing_and_needs_no_promise(tmp_path):
    st, log = _play(tmp_path, lambda i: inp.Look(), practice=True, ok=False)
    assert log == [] and st["decisions"] > 100 and st["practice"] is True


# --------------------------------------------------------------------------- the library


def test_recordings_and_ais_are_still_there_after_a_restart(tmp_path):
    _record(tmp_path, lambda i: (True, inp.Look(keys={"W"})))
    ref = _bundle(tmp_path)
    _bundle(tmp_path, "downloaded", dataset="someone-elses")
    got = lib.library(tmp_path)
    assert [r["game"] for r in got["recordings"]] == ["my mmo"] and got["recordings"][
        0
    ]["layout"] == "mmorpg"
    assert [(a["ref"], a["score"], a["keys"], a["window"]) for a in got["ais"]] == [
        (ref, 0.8, ["W"], "My MMO")
    ]
    with pytest.raises(ValueError):
        lib.delete(tmp_path, "recording", "someone-elses")
    with pytest.raises((ValueError, FileNotFoundError)):
        lib.delete(tmp_path, "recording", "me-../../secrets")
    left = lib.delete(tmp_path, "recording", got["recordings"][0]["id"])
    assert left["recordings"] == [] and len(left["ais"]) == 1
    assert lib.delete(tmp_path, "ai", ref)["ais"] == []


# --------------------------------------------------------------------------- the training process


def _walker(i):
    """Walks when the picture is light, jumps in between: something a tiny training can learn."""
    return True, inp.Look(keys={"W"} if (i // 30) % 2 else set(), typed=[])


def test_training_runs_in_its_own_process_and_can_be_stopped(tmp_path):
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    _record(tmp_path, _walker, seconds=60)
    plan = tmo.make_plan(tmp_path, "me-my-mmo-20261225-100000", "My MMO", "quick")
    m = tmo.MmoTrainer(tmp_path)
    m.start(plan, plan["plan_hash"])
    end = time.monotonic() + 120
    while m.busy() and m._proc is None and time.monotonic() < end:
        time.sleep(0.02)
    child = m._proc
    assert child is not None and child.pid != os.getpid()
    st = m.cancel()
    assert st["phase"] == "cancelled" and child.poll() is not None
    assert not list(
        (tmp_path / "premium" / "mmorpg_runs").glob("*/student_manifest.json")
    )
    changed = tmp_path / "premium" / "datasets" / plan["dataset_id"] / "manifest.json"
    changed.write_text(changed.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(tmo.PlanError, match="recording changed"):
        m.start(plan, plan["plan_hash"])


def test_an_error_in_training_is_said_in_plain_words(tmp_path):
    from bot_mmorpg.plugins.ai_training.mmorpg_trainer import TrainerError
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    assert "ran out of memory" in tmo.plain(MemoryError())
    assert tmo.plain(TrainerError("too short")) == "too short"
    assert tmo.plain(KeyError("x")).startswith("KeyError")


def test_the_plan_learns_from_all_recordings_of_the_same_game(tmp_path):
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    _record(tmp_path, _walker, seconds=30)
    root = tmp_path / "premium" / "datasets"
    first = root / "me-my-mmo-20261225-100000"
    import shutil

    for name, game in (
        ("me-my-mmo-20261225-110000", None),
        ("me-other-20261225-110000", "Other game"),
    ):
        shutil.copytree(first, root / name)
        man = json.loads((root / name / "manifest.json").read_text(encoding="utf-8"))
        man.update(dataset_id=name, **({"game": game} if game else {}))
        (root / name / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    more = lib.same_game(tmp_path, first.name)
    assert more == ["me-my-mmo-20261225-110000"]
    plan = tmo.make_plan(tmp_path, first.name, "My MMO", "quick", more)
    assert plan["datasets"] == [first.name, *more] and set(plan["fingerprints"]) == set(
        plan["datasets"]
    )


def test_the_check_uses_later_parts_of_the_play_never_neighbours():
    """Regression: blocks of a few seconds were split at random, so the test asked about pictures next to the learned."""
    from bot_mmorpg.plugins.ai_training.mmorpg_trainer import split_recording

    eps = [
        {
            "episode_id": f"ep-{i:04d}",
            "frames": 50,
            "meta": {"session": "s", "segment": 0},
        }
        for i in range(120)
    ]
    parts = split_recording(
        {"episodes": eps}, {"train": 0.7, "val": 0.15, "test": 0.15}
    )
    where = {int(e[3:]): k for k, v in parts.items() for e in v}
    for i, k in where.items():
        assert where.get(i + 1, k) == k  # another part starts only after a gap
    assert len(parts["test"]) == 18 and len(parts["val"]) == 18


@pytest.mark.skipif(sys.platform != "win32", reason="the real Windows input layer")
def test_windows_reads_every_key_and_tells_ours_from_yours():
    """On GitHub's Windows machines: keys sent the way the AI sends them arrive, and are known to be the AI's."""
    w = inp.InputWatcher().start()
    try:
        s = inp.system_sender()
        time.sleep(0.3)
        w.take()
        for name in ("W", "1", "F5", "Tab", "Up"):
            s.key(name, True)
            time.sleep(0.05)
            s.key(name, False)
            time.sleep(0.05)
        s.move(30, 0)
        time.sleep(0.3)
        look = w.take()
    finally:
        w.stop()
    assert {"W", "1", "F5", "Tab", "Up"} <= set(look.typed), look
    assert not look.human, look  # what our own AI presses is not a takeover


def test_folder_of_the_package_is_found_for_the_training_process():
    import bot_mmorpg

    assert (
        Path(bot_mmorpg.__file__).resolve().parents[1] / "bot_mmorpg" / "plugins"
    ).is_dir()


def test_training_process_loads_torch_while_it_watches_the_app_and_leaves_with_it():
    """Windows froze here: a thread waiting on stdin blocked the import of torch in the main thread."""
    import subprocess

    pytest.importorskip("torch")
    code = (
        "import sys, threading, os; sys.path.insert(0, sys.argv[1]); sys.stdin.readline()\n"
        "from bot_mmorpg.plugins.gameplay import teach_mmo\n"
        "def leave():\n    teach_mmo.wait_until_the_app_closes(0.05); os._exit(3)\n"
        "threading.Thread(target=leave, daemon=True).start()\n"
        "import time; time.sleep(0.3)\n"
        "import numpy, torch; print('loaded', flush=True); time.sleep(60)\n"
    )
    src = str(Path(__file__).resolve().parents[1] / "src")
    p = subprocess.Popen(
        [sys.executable, "-u", "-c", code, src],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    timer = threading.Timer(120, p.kill)
    timer.start()
    try:
        p.stdin.write(b"go\n")
        p.stdin.flush()
        assert p.stdout.readline().strip() == b"loaded"  # empty if it had to be killed
        assert p.poll() is None  # it stays while the app is open
        p.stdin.close()
        assert p.wait(timeout=20) == 3  # and leaves when the app closes
    finally:
        timer.cancel()
        p.kill()
        p.stdout.close()


def test_answers_for_the_loss_are_64_bit_on_every_system():
    """Windows: numpy's plain ``int`` is 32 bits and torch refused it ("expected scalar type Long but found Int")."""
    from bot_mmorpg.plugins.ai_training import aim_net

    assert aim_net.cells(np.array([[0.1, 0.9]], np.float32)).dtype == np.int64
    assert kp.look_bins(np.array([-50.0, 0.0, 50.0])).dtype == np.int64


def test_stop_reports_cancelled_even_if_a_helper_keeps_the_pipe_open(tmp_path):
    """Windows CI (2026-12-26): the training process ended, but its output pipe stayed open a moment longer, so the
    reading thread still waited and the screen kept saying 'training'. Stop must report 'cancelled' once it ended."""
    import subprocess as sp
    import sys as _sys
    import threading

    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    m = tmo.MmoTrainer(tmp_path)
    proc = sp.Popen([_sys.executable, "-c", "import time; time.sleep(60)"])
    gate = threading.Event()
    m._proc = proc
    m._thread = threading.Thread(
        target=gate.wait, daemon=True
    )  # a reader that does not finish by itself
    m._thread.start()
    m._set(phase="training", progress={"stage": "training"})
    t0 = time.monotonic()
    st = m.cancel()
    gate.set()
    assert (
        st["phase"] == "cancelled"
        and proc.poll() is not None
        and time.monotonic() - t0 < 40
    )
