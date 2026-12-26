"""Learning Lab inspector: finds bad lessons, reads only, never overwrites a report."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _mod():
    spec = importlib.util.spec_from_file_location(
        "lab_inspect", ROOT / "devtools/learning_lab/inspect_recordings.py"
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _lesson(path, pics, acts):
    np.savez_compressed(path, pics=pics, acts=acts)


def test_finds_black_frozen_short_and_one_action_lessons(tmp_path):
    m = _mod()
    rng = np.random.default_rng(0)
    good = rng.integers(0, 255, (60, 18, 32, 3), dtype=np.uint8)
    turns = np.stack([rng.uniform(-40, 40, 60), np.ones(60), np.zeros(60)], 1).astype(
        np.float32
    )
    _lesson(tmp_path / "good.npz", good, turns)
    _lesson(tmp_path / "black.npz", np.zeros_like(good), turns)
    frozen = good.copy()
    frozen[10:40] = good[10]
    _lesson(tmp_path / "frozen.npz", frozen, turns)
    _lesson(tmp_path / "short.npz", good[:10], turns[:10])
    _lesson(tmp_path / "same.npz", good, np.zeros((60, 3), np.float32))
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.npz")}
    rep = m.inspect(tmp_path, "open_world")
    assert rep["files"] == 5 and rep["bad"] == ["black", "frozen", "same", "short"]
    assert {
        p.name: p.read_bytes() for p in tmp_path.glob("*.npz")
    } == before  # read-only


def test_report_goes_to_a_new_folder_and_is_never_overwritten(tmp_path, monkeypatch):
    m = _mod()
    monkeypatch.setattr(m, "OUT", tmp_path / "lab")
    src = tmp_path / "in"
    src.mkdir()
    np.savez_compressed(
        src / "x.npz",
        frames=np.zeros((40, 8, 8, 3), np.uint8) + 100,
        acts=np.arange(40) % 3,
    )
    assert (
        m.main(["--format", "mission", "--input", str(src), "--experiment", "e1"]) == 0
    )
    assert (tmp_path / "lab/e1/inspect.json").exists()
    with pytest.raises(SystemExit):
        m.main(["--format", "mission", "--input", str(src), "--experiment", "e1"])
