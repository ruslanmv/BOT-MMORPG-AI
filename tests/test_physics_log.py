"""The shared physics research history (docs/physics) stays complete and is never overwritten."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "docs/physics"
spec = importlib.util.spec_from_file_location("physics_log", ROOT / "log.py")
log = importlib.util.module_from_spec(spec)
spec.loader.exec_module(log)


def test_every_result_is_complete():
    assert log.entries()
    assert {e["file"]: log.problems(e) for e in log.entries() if log.problems(e)} == {}


def test_a_new_result_must_be_filled_in_and_is_never_overwritten(tmp_path):
    path = log.new("core", "Ball | in one second", tmp_path)
    assert "numbers" in log.problems(log.read(path))
    with pytest.raises(SystemExit):
        log.new("core", "Ball | in one second", tmp_path)


def test_the_table_has_every_result_newest_first():
    rows = log.entries()
    text = log.table(rows)
    assert all(f"entries/{e['file']}" in text for e in rows)
    assert text.index(rows[-1]["file"]) < text.index(rows[0]["file"])
