"""TORCS driver (docs/torcs-task.md): fixed track split, the rule, and a practice loop that really improves."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "torcs"))
import final  # noqa: E402
import practice  # noqa: E402
import torcs  # noqa: E402


def test_split_is_the_one_in_the_task_doc():
    s = torcs.SPLIT
    every = sorted(t for v in s.values() for t in v)
    assert len(every) == len(set(every)) == 21
    assert s["final"] == [t for i, t in enumerate(every) if i % 3 == 0]
    assert not {r for r in practice.ref_times()} & set(s["final"])


def _res(times):
    return {t: {"why": "finished" if x else "stuck", "time": x} for t, x in zip(torcs.SPLIT["final"], times)}  # fmt: skip


def test_rule():
    stock = {t: {d: {"why": "finished", "time": v} for d, v in zip("abcd", (90, 100, 110, 120))} for t in torcs.SPLIT["final"]}  # fmt: skip
    slow = _res([200] * 7)
    assert final.verdict(_res([95] * 5 + [115] * 2), slow, stock)["verdict"] == "PASS"
    assert final.verdict(_res([95] * 4 + [115] * 3), slow, stock)["verdict"] == "FAIL"
    assert final.verdict(_res([95] * 6 + [None]), slow, stock)["verdict"] == "FAIL"
    assert final.verdict(_res([95] * 7), _res([200] * 6 + [94]), stock)["verdict"] == "FAIL"  # fmt: skip


def test_practice_search_improves():
    goal = np.linspace(-1, 1, 12)
    es = practice.CMA(np.zeros(12), 0.3, np.ones(12), 16, 0)
    for _ in range(80):
        es.tell(((es.ask() - goal) ** 2).sum(1))
    assert ((es.m - goal) ** 2).sum() < 0.05
    assert len(practice.start_net()) == practice.NPAR


def test_unfinished_and_broken_races_cost_more():
    ok = {"why": "finished", "time": 100, "damage": 0, "off": 0}
    bad = {"why": "stuck", "time": 60, "dist": 1000, "length": 2000, "damage": 500, "off": 3}  # fmt: skip
    assert practice.cost(ok, 100, 3) == 1.0 < practice.cost(bad, 100, 3) < practice.cost({"why": "error"}, 100, 3)  # fmt: skip
