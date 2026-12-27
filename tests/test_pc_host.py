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
    assert set(h.STEPS) == {"key", "hold", "mouse", "move_window"}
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
