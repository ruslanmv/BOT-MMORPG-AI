"""Fight or run (devtools/survival/strategy.py), and reading an enemy's level (levels.py)."""

import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "devtools" / "survival"))
import levels  # noqa: E402
import strategy as st  # noqa: E402


def test_it_fights_only_with_a_good_chance():
    b = st.Book()
    assert st.decide(10, 20, 1, b)[0] == "fight"
    assert st.decide(20, 20, 2, b)[0] == "fight"
    for level, mine, n in ((None, 20, 1), (10, 0, 1), (10, 20, 0), (10, 20, 3), (29, 20, 1), (26, 20, 2)):  # fmt: skip
        assert st.decide(level, mine, n, b)[0] == "run", (level, mine, n)


def test_costly_or_lost_fights_teach_it_to_run(tmp_path):
    f = tmp_path / "b.jsonl"
    b = st.Book(f)
    b.add(0, 1, 0.7, True)
    assert st.decide(20, 20, 1, b)[0] == "run"
    assert st.decide(5, 20, 1, b)[0] == "fight"  # far weaker: another kind of fight
    assert st.Book(f).rows == b.rows
    c = st.Book()
    c.add(-10, 1, 0.1, False)
    assert c.cost(-10) == 0.5
    d = st.Book()
    for _ in range(5):
        d.add(0, 1, 0.05, True)
    assert d.cost(0) == 0.05  # five easy ones: the first guess is no longer needed


def test_level_text():
    good = {"Lv. 10": 10, "Lv.10": 10, "LV 7": 7, "lv. 93": 93, "Iv. 10": 10}
    assert {t: levels.parse(t) for t in good} == good
    for bad in ("10", "Lv.", "Lv. 0", "Lv. 400", "Level 10 boss", "538/2585"):
        assert levels.parse(bad) is None


FAKE = """
import json,struct,sys
said = iter(%r)
while len(h := sys.stdin.buffer.read(4)) == 4:
    sys.stdin.buffer.read(struct.unpack(">I", h)[0]); print(json.dumps(next(said)), flush=True)
"""


def test_a_level_needs_two_equal_readings_and_gets_old(tmp_path):
    pytest.importorskip("cv2")
    said = [[["Lv. 10", 0.99]], [["Lv. 70", 0.4]], [["Lv. 10", 0.95]]]
    r = levels.Reader(tmp_path, command=[sys.executable, "-c", FAKE % said])
    full, got = np.zeros((720, 1280, 3), np.uint8), []
    for t in range(3):
        r.look(float(t), full, [(0.4, 0.3, 0.5, 0.31)])
        end = time.time() + 20
        while r.busy and time.time() < end:
            time.sleep(0.01)
        got.append(r.level(float(t)))
    assert got == [None, None, 10] and r.level(60.0) is None
    assert len(list(tmp_path.glob("*.png"))) == 3
    r.look(
        4.0, full, [(0.4, 0.3, 0.5, 0.31)]
    )  # the program has ended: unknown, no error
    while r.busy:
        time.sleep(0.01)
    assert r.p is None
    r.close()


def test_without_the_reader_every_level_is_unknown(monkeypatch):
    monkeypatch.setattr(levels, "python", lambda: None)
    r = levels.Reader()
    r.look(0.0, None, [(0, 0, 1, 1)])
    assert r.level(0.0) is None
