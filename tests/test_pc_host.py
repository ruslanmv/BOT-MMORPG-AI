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
    assert set(h.STEPS) == {"screenshot", "key", "hold", "mouse", "move_window"}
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
