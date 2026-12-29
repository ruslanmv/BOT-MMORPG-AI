"""The exam of the schooled eyes (devtools/open_datasets/exam.py): a real gain passes, none does not, too little is no answer."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "open_datasets")
)
import exam  # noqa: E402

exam.DRAWS = 200


def made(few, many, n=1200, share=0.3):
    d = np.random.default_rng(1)
    shut, world = (d.random(n) < share).astype(float), np.arange(n) % 40
    up = {("schooled", 20): few, ("schooled", 100): many}
    a = {
        (k, m, s): d.normal(0, 1, n) + shut * (1.0 + up.get((k, m), 0.0))
        for k in exam.KINDS
        for m in exam.AMOUNTS
        for s in exam.SEEDS
    }
    return a, shut, world


def test_auc():
    assert exam.auc(np.array([1, 2, 3, 4.0]), np.array([0, 0, 1, 1])) == 1.0
    assert exam.auc(np.ones(4), np.array([0, 0, 1, 1])) == 0.5


@pytest.mark.parametrize(
    "few,many,verdict", [(0.6, 0.2, "passed"), (0, 0, "failed"), (0.6, -0.5, "failed")]
)
def test_verdicts(few, many, verdict):
    assert exam.decide(*made(few, many))["verdict"] == verdict


def test_too_few_closed_ways_say_nothing():
    assert exam.decide(*made(0.6, 0.2, share=0.03))["verdict"] == "cannot be said"
