"""The small statistics behind docs/autonomy-math.md, and that its football numbers match the saved results."""

import importlib.util
import json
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


def test_document_says_what_was_measured():
    folder = ROOT / "docs/autonomy-math-results"
    rows = [json.loads(x) for x in (folder / "plan.jsonl").read_text().splitlines()]
    text = (ROOT / "docs/autonomy-math.md").read_text(encoding="utf-8")
    for mode in ("base", "fair", "oracle"):
        m = [r for r in rows if r["mode"] == mode]
        assert len({r["seed"] for r in m}) == len(m) == 8
        assert f"{sum(r['ours'] for r in m)} : {sum(r['theirs'] for r in m)}" in text
