"""The one test of student 1 (devtools/nav_data/student_test.py): its four limits, and that it is played once."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "nav_data"))
import student_test as st  # noqa: E402

GOOD = {
    "not_open_found": 0.7,
    "open_called_not_open": 0.1,
    "right": 0.86,
    "always_open_right": 0.75,
}


def test_the_four_limits():
    assert all(st.verdict(GOOD, 10).values())
    for change in (
        {"not_open_found": 0.699},
        {"open_called_not_open": 0.101},
        {"right": 0.75},
    ):
        assert list(st.verdict(GOOD | change, 5).values()).count(False) == 1
    assert not st.verdict(GOOD, 10.1)["one look <= 10 ms"]


def test_a_rounded_number_does_not_pass():
    """699 of 999 found is 69.97 %: under the limit, though it reads 70.0 %."""
    import numpy as np

    p, shut = np.zeros(1999), np.zeros(1999)
    shut[:999], p[:699] = 1, 1
    assert st.we.numbers(p, shut, 0.5)["not_open_found"] == 0.7
    exact = st.we.numbers(p, shut, 0.5, digits=15)
    assert not st.verdict(exact, 5)["not_open_found >= 0.70"]


def test_it_is_played_once(tmp_path, monkeypatch):
    out = tmp_path / "r.json"
    out.write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "w", "d", "1-2", str(out)])
    with pytest.raises(SystemExit, match="once"):
        st.main()
