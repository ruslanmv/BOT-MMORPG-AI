"""The administrator helper: only control.py's own steps, holds are short, and it refuses without the owner's switch."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

FILE = Path(__file__).resolve().parents[1] / "devtools/pc_control/host.py"
sys.path.insert(0, str(FILE.parent))
spec = importlib.util.spec_from_file_location("pc_host", FILE)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


def test_only_known_steps_and_short_holds():
    assert set(h.STEPS) == {
        "key",
        "hold",
        "mouse",
        "move_window",
        "drive",
        "click",
        "drag",
    }
    assert h.LONGEST_HOLD <= 5


def test_send_refuses_when_the_helper_is_not_running(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    for step in ("screenshot", "hold"):
        with pytest.raises(SystemExit):
            h.send(step)


def test_a_picture_is_taken_by_the_session_and_never_by_the_administrator_helper(
    tmp_path, monkeypatch
):
    """The helper used to write pictures as administrator to any path a step named, with the user's own search path."""
    import control

    monkeypatch.setattr(h, "QUEUE", tmp_path)
    monkeypatch.setattr(h, "owner_switches", lambda: {})
    monkeypatch.setattr(
        control, "screenshot", lambda exe, out=None, width=0: {"exe": exe, "png": out}
    )
    (tmp_path / "ready.json").write_text(json.dumps({"exe": "Game.exe"}))
    assert h.send("screenshot", out="a.png", width=1920) == {
        "ok": True,
        "exe": "Game.exe",
        "png": "a.png",
    }
    assert not list(tmp_path.glob("*.step.json"))  # nothing was handed to the helper
    assert (
        "Path"
        not in FILE.read_text(encoding="utf-8")
        .split("def owner_switches")[1]
        .split("def pause_pressed")[0]
    )


def test_send_writes_one_step_and_reads_the_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    (tmp_path / "ready.json").write_text("{}")
    import threading

    def helper():
        import time

        for _ in range(200):
            jobs = list(tmp_path.glob("*.step.json"))
            if jobs:
                s = json.loads(jobs[0].read_text())
                (tmp_path / f"{s['id']}.done.json").write_text(
                    json.dumps({"ok": True, "got": s["action"], "args": s["args"]})
                )
                return
            time.sleep(0.01)

    threading.Thread(target=helper).start()
    assert h.send("hold", keys="w", seconds=1.0) == {
        "ok": True,
        "got": "hold",
        "args": {"keys": "w", "seconds": 1.0},
    }


def test_the_helper_refuses_without_the_owners_switch(monkeypatch):
    monkeypatch.setattr(h, "owner_switches", lambda: {})
    monkeypatch.delenv("BOTMMO_PC_CONTROL", raising=False)
    monkeypatch.delenv("BOTMMO_PC_GAMES", raising=False)
    import control

    with pytest.raises(control.ControlError):
        h.serve("GenshinImpact.exe")


def _fake_windows(monkeypatch, front):
    """control.hold without Windows: which keys go down and up, and which window is in front at each look."""
    import control

    keys = []
    user32 = type("U", (), {"GetForegroundWindow": lambda self: front()})()
    monkeypatch.setattr(control, "_win", lambda: (None, None, user32))
    monkeypatch.setattr(control, "_front", lambda exe: ({"exe": exe, "hwnd": 7}, None))
    monkeypatch.setattr(control, "vk_of", lambda k: k)
    monkeypatch.setattr(control, "_send", lambda vk, down: keys.append((vk, down)))
    monkeypatch.setattr(control, "audit", lambda row: None)
    return control, keys


def test_keys_are_let_go_early_when_asked_or_when_another_window_comes(monkeypatch):
    """2026-12-27: a hold used to sleep blindly for its whole time, up to four seconds of walking."""
    up_down = [("w", True), ("d", True), ("d", False), ("w", False)]
    control, keys = _fake_windows(monkeypatch, lambda: 7)
    r = control.hold("G.exe", "w+d", 0.1)
    assert r["early"] == "" and abs(r["seconds"] - 0.1) < 0.03 and keys == up_down
    keys.clear()
    asked = iter([False, False, True])
    r = control.hold("G.exe", "w+d", 5, let_go=lambda: next(asked))
    assert r["early"] == "asked to let go" and r["seconds"] < 0.5 and keys == up_down
    control, keys = _fake_windows(monkeypatch, lambda: 8)
    r = control.hold("G.exe", "w+d", 5)
    assert "another window" in r["early"] and r["seconds"] < 0.5 and keys == up_down


def test_the_session_tells_the_helper_to_let_go_and_says_why(tmp_path, monkeypatch):
    import threading
    import time

    monkeypatch.setattr(h, "QUEUE", tmp_path)
    (tmp_path / "ready.json").write_text("{}")

    def helper():  # holds until the session's flag is there
        for _ in range(400):
            for job in tmp_path.glob("*.step.json"):
                s = json.loads(job.read_text())
                assert "watch" not in s["args"]
                while not (tmp_path / f"{s['id']}.let_go").exists():
                    time.sleep(0.005)
                job.unlink()
                (tmp_path / f"{s['id']}.done.json").write_text(
                    json.dumps({"ok": True, "seconds": 0.3})
                )
                return
            time.sleep(0.005)

    def blind():
        raise RuntimeError("no new picture from the game window")

    looks = iter(["", "", "health went down"])
    for watch, why in (
        (lambda: next(looks), "health went down"),
        (blind, "cannot see"),
    ):
        threading.Thread(target=helper).start()
        r = h.send("hold", keys="w", seconds=4.0, timeout=5, watch=watch)
        assert r["ok"] and r["seconds"] == 0.3 and why in r["let_go"]
        assert not list(tmp_path.glob("*.let_go"))


def test_driven_keys_are_let_go_by_themselves_unless_renewed():
    log = []
    d = h.Driver(lambda k: log.append(("down", k)), lambda k: log.append(("up", k)))
    d.drive(["w"], 1.0, now=0.0)
    assert not d.tick(0.9) and d.held == ["w"]
    d.drive(["w", "d"], 1.0, now=0.9)  # renewed and turned: only d is pressed new
    assert log == [("down", "w"), ("down", "d")]
    assert d.tick(2.0) and d.held == [] and log[-2:] == [("up", "d"), ("up", "w")]


def test_a_drive_is_never_longer_than_the_limit_and_stop_lets_go():
    log = []
    d = h.Driver(lambda k: log.append(("down", k)), lambda k: log.append(("up", k)))
    d.drive(["w"], 60, now=0.0)
    assert d.until == h.LONGEST_DRIVE and d.tick(h.LONGEST_DRIVE)
    d.drive(["s"], 1.0, now=10.0)
    d.drive([], 1.0, now=10.1)  # nothing held any more
    assert log[-1] == ("up", "s") and d.held == []


def test_driven_keys_never_land_in_another_window():
    """2026-12-27: the same keys could be renewed on and on while another window was in front."""
    log, front = [], [True]
    d = h.Driver(
        lambda k: log.append(("down", k)),
        lambda k: log.append(("up", k)),
        lambda: front[0],
    )
    d.drive(["w"], 1.0, now=0.0)
    assert not d.tick(0.1) and not d.lost
    front[0] = False
    assert d.tick(0.2) and d.held == [] and log[-1] == ("up", "w") and d.lost


def test_a_key_that_could_not_be_pressed_is_still_let_go():
    up = []

    def press(k):
        if k == "d":
            raise RuntimeError("no")

    d = h.Driver(press, up.append)
    with pytest.raises(RuntimeError):
        d.drive(["w", "d"], 1.0, now=0.0)
    d.stop()
    assert up == ["d", "w"] and d.held == []


def test_half_written_answers_are_read_again(tmp_path, monkeypatch):
    """2026-12-27: the explorer read an answer while the helper was still writing it (an empty file) and crashed."""
    import threading
    import time

    monkeypatch.setattr(h, "QUEUE", tmp_path)
    (tmp_path / "ready.json").write_text("{}")

    def helper():
        for _ in range(400):
            jobs = list(tmp_path.glob("*.step.json"))
            if jobs:
                s = json.loads(jobs[0].read_text())
                done = tmp_path / f"{s['id']}.done.json"
                done.write_text("")  # being written ...
                time.sleep(0.1)
                done.write_text(json.dumps({"ok": True}))  # ... and finished
                return
            time.sleep(0.005)

    threading.Thread(target=helper).start()
    assert h.send("drive", keys=["w"], seconds=1.0) == {"ok": True}


def test_a_turn_while_walking_keeps_the_keys_and_is_small():
    """An own small step inside "drive": the "mouse" step lets go of the keys first."""
    code = FILE.read_text(encoding="utf-8")
    part = code[code.index('if step["action"] == "drive"') : code.index("driver.stop()  # any other step")]  # fmt: skip
    assert "control.mouse(exe,turn,0" in "".join(part.split()) and "driver.held" in part
    assert "driver.stop" not in part and h.MOST_TURN <= 2000


def test_one_yes_lasts_across_new_versions_and_ends_on_the_owners_word(tmp_path, monkeypatch):  # fmt: skip
    """The owner, 2026-12-27: not a new Windows question for every new version."""
    control, _ = _fake_windows(monkeypatch, lambda: 7)
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    monkeypatch.setattr(h, "BEAT_S", 0.05)
    monkeypatch.setattr(h, "pause_pressed", lambda: False)
    monkeypatch.setattr(h, "owner_switches", lambda: {})
    monkeypatch.setattr(control, "_find", lambda exe: {"exe": exe})
    looks = [0]

    def check(exe, what):
        looks[0] += 1
        if looks[0] == 2:
            assert h.running()["current"]
        if looks[0] > 5:  # the owner switched it off
            raise control.ControlError("off")

    monkeypatch.setattr(control, "check", check)
    assert h.serve("G.exe") == 0 and looks[0] == 6
    assert h.running() is None and h.QUIET_S >= 8 * 3600


def test_the_helper_leaves_when_the_game_is_gone(tmp_path, monkeypatch):
    control, _ = _fake_windows(monkeypatch, lambda: 7)
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    monkeypatch.setattr(h, "BEAT_S", 0.05)
    monkeypatch.setattr(h, "GONE_S", 0.2)
    monkeypatch.setattr(h, "pause_pressed", lambda: False)
    monkeypatch.setattr(h, "owner_switches", lambda: {})
    monkeypatch.setattr(control, "check", lambda exe, what: None)

    def gone(exe):
        raise control.ControlError("no window")

    monkeypatch.setattr(control, "_find", gone)
    assert h.serve("G.exe") == 0


def test_an_old_or_left_over_helper_is_told_apart(tmp_path, monkeypatch):
    import os

    monkeypatch.setattr(h, "QUEUE", tmp_path)
    f = tmp_path / "ready.json"
    f.write_text(json.dumps({"exe": "G.exe"}))
    assert h.running()["current"] is False
    f.write_text(json.dumps({"exe": "G.exe", "version": h.VERSION}))
    assert h.running()["current"] is True
    os.utime(f, (1, 1))
    assert h.running() is None


def test_the_helper_never_loads_code_from_the_folder_again():
    code = FILE.read_text(encoding="utf-8")
    assert not any(w in code for w in ("importlib", "exec(", "execv", "subprocess", "runpy"))  # fmt: skip


def test_the_helper_shows_it_is_there_while_it_walks_and_lets_go_when_switched_off(tmp_path, monkeypatch):  # fmt: skip
    control, keys = _fake_windows(monkeypatch, lambda: 7)
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    monkeypatch.setattr(h, "BEAT_S", 0.05)
    monkeypatch.setattr(h, "pause_pressed", lambda: False)
    monkeypatch.setattr(h, "owner_switches", lambda: {})
    monkeypatch.setattr(control, "_find", lambda exe: {"exe": exe})
    looks = [0]

    def check(exe, what):
        looks[0] += 1
        if looks[0] == 2:
            step = {"id": "1", "action": "drive", "args": {"keys": "w", "seconds": 1.5}}
            (tmp_path / "1.step.json").write_text(json.dumps(step))
        if looks[0] == 6:
            assert keys == [("w", True)]
            raise control.ControlError("off")

    monkeypatch.setattr(control, "check", check)
    assert h.serve("G.exe") == 0 and keys == [("w", True), ("w", False)]


def _desk(monkeypatch, front, comes=True):
    """A pretend Windows desk: which window is in front, how often focus was asked for, and every mouse move."""
    import control

    desk = {"front": front, "asked": 0, "moves": []}

    class U:
        def GetForegroundWindow(self):
            return desk["front"]

        def mouse_event(self, what, dx, dy, *_):
            desk["moves"].append((dx, dy))

    def focus(hwnd):
        desk["asked"] += 1
        if comes:
            desk["front"] = hwnd

    monkeypatch.setattr(control, "_win", lambda: (None, None, U()))
    monkeypatch.setattr(control, "_find", lambda exe: {"exe": exe, "hwnd": 7})
    monkeypatch.setattr(control, "_focus", focus)
    monkeypatch.setattr(control, "check", lambda *a: None)
    monkeypatch.setattr(control, "client_rect", lambda hwnd: [0, 0, 10, 10])
    monkeypatch.setattr(control, "audit", lambda row: None)
    return control, desk


def test_a_game_already_in_front_is_not_brought_there_again(monkeypatch):
    control, desk = _desk(monkeypatch, 7)
    control.mouse("G.exe", 1035, -40, 0.2)
    assert desk["asked"] == 0
    assert [sum(m) for m in zip(*desk["moves"])] == [1035, -40]
    assert len(desk["moves"]) > 3


def test_another_window_in_front_still_never_gets_input(monkeypatch):
    control, desk = _desk(monkeypatch, 3)
    control.mouse("G.exe", 10, 0, 0.02)
    assert desk["asked"] == 1 and desk["front"] == 7
    control, desk = _desk(monkeypatch, 3, comes=False)
    with pytest.raises(control.ControlError):
        control.mouse("G.exe", 10, 0, 0.02)
    assert not desk["moves"]


def test_the_status_check_can_read_the_version_number():
    """The connector reads it from the file; a formatter once spread it over three lines and it was no longer found."""
    import re

    m = re.search(r"^VERSION = (\d+)", FILE.read_text(encoding="utf-8"), re.M)
    assert m and int(m[1]) == h.VERSION


def test_a_turn_is_smooth_starts_and_ends_gently_and_stops_for_another_window(monkeypatch):  # fmt: skip
    control, desk = _desk(monkeypatch, 7)
    clock = [0.0]
    fake = type("T", (), {"perf_counter": staticmethod(lambda: clock[0]), "sleep": staticmethod(lambda s: clock.__setitem__(0, clock[0] + s))})  # fmt: skip
    monkeypatch.setattr(control, "time", fake)
    control.mouse("G.exe", 517, 0, h.turn_seconds(517))
    m = [x for x, _ in desk["moves"]]
    assert (
        sum(m) == 517 and 0.35 < clock[0] < 0.45 and h.turn_seconds(h.MOST_TURN) < 0.9
    )
    assert max(m) < 30 and sum(m[:4]) < 0.05 * 517 and sum(m[-4:]) < 0.05 * 517
    desk["moves"].clear()

    def other(s):
        clock[0] += s
        desk["front"] = 3

    fake.sleep = staticmethod(other)
    with pytest.raises(control.ControlError):
        control.mouse("G.exe", 517, 0, 0.4)
    assert len(desk["moves"]) == 1
