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
        "screenshot",
        "key",
        "hold",
        "mouse",
        "move_window",
        "drive",
        "click",
    }
    assert h.LONGEST_HOLD <= 5


def test_send_refuses_when_the_helper_is_not_running(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "QUEUE", tmp_path)
    with pytest.raises(SystemExit):
        h.send("screenshot")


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
