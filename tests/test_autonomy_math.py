"""The small statistics behind docs/autonomy-math.md."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "read_results", ROOT / "devtools/autonomy_math/read_results.py"
)
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)


def test_what_a_test_proves():
    assert abs(rr.at_least(20, 20) - 0.05 ** (1 / 20)) < 1e-6
    assert rr.at_least(12, 20) < 12 / 20


def test_sign_flip():
    assert rr.sign_flip([1, 1, 1]) == 1 / 8
    assert rr.sign_flip([1, -1]) > 0.5
