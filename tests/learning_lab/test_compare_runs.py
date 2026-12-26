"""Learning Lab compare: only paired seeds count, a lucky small gain is 'not shown', a clear gain is 'better'."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _mod():
    spec = importlib.util.spec_from_file_location(
        "lab_compare", ROOT / "devtools/learning_lab/compare_runs.py"
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


def test_small_gain_is_not_shown_and_clear_gain_is_better(tmp_path):
    m = _mod()
    old = {s: False for s in range(20)}
    small = {**old, 0: True, 1: True}
    big = {s: s < 15 for s in range(20)}
    assert m.compare(old, small)["verdict"] == "not shown"
    r = m.compare(old, big)
    assert r["verdict"] == "better" and r["new_wins"] == 15 and r["sign_test_p"] < 0.001
    assert m.compare(big, old)["verdict"] == "worse"


def test_only_paired_seeds_count_and_file_loading(tmp_path):
    m = _mod()
    a = _write(
        tmp_path / "a.jsonl",
        [{"seed": 1, "arrived": False}, {"seed": 2, "arrived": False}],
    )
    b = _write(
        tmp_path / "b.jsonl",
        [{"seed": 2, "arrived": True}, {"seed": 9, "arrived": True}, {"error": "x"}],
    )
    r = m.compare(m.load(a, "arrived"), m.load(b, "arrived"))
    assert r["paired_seeds"] == 1 and r["only_in_old"] == 1 and r["only_in_new"] == 1
    assert r["new"]["passed"] == 1 and r["verdict"] == "not shown"
    lo, hi = m.wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
