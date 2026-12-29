"""docs/physics is complete and its helper works."""

import importlib.util
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("physics_log", ROOT / "devtools/physics/log.py")
pl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pl)


def test_every_entry_is_complete():
    assert pl.problems(pl.HOME / "log") == []


def test_gaps_are_found(tmp_path):
    shutil.copytree(pl.HOME, tmp_path / "physics")
    p = next((tmp_path / "physics/log").glob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("outcome: ", "outcome: great "), encoding="utf-8")
    assert any("outcome" in x for x in pl.problems(tmp_path / "physics/log"))


def test_new_entry_is_unfinished_until_filled(tmp_path, monkeypatch):
    shutil.copytree(pl.HOME, tmp_path / "physics")
    monkeypatch.setattr(pl, "HOME", tmp_path / "physics")
    p = pl.new(type("A", (), {"session": "pc", "game": "x", "title": "A new try"}))
    assert any(p.name in x for x in pl.problems(tmp_path / "physics/log"))


def test_table_lists_all():
    table = pl.build(pl.HOME)
    assert all(p.name in table for p in (pl.HOME / "log").glob("*.md"))
