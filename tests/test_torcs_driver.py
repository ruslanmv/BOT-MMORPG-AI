"""TORCS driver (docs/torcs-task.md): fixed track split, the rule, and a practice loop that really improves."""

import importlib
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1] / "devtools" / "torcs"
NAMES = ("torcs", "tracks", "practice", "final", "final_v2")


def _load():
    """Load the scripts, then forget their short names: other tools have a final.py too (StarCraft II)."""
    before = {n: sys.modules.pop(n, None) for n in NAMES}
    sys.path.insert(0, str(HERE))
    try:
        return [importlib.import_module(n) for n in NAMES]
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
            if before[n] is not None:
                sys.modules[n] = before[n]


torcs, gen, practice, final, v2 = _load()


def test_other_tools_can_still_load_their_own_final():
    assert "torcs" not in str(getattr(sys.modules.get("final"), "__file__", ""))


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


def test_v2_rule():
    new = [f"gen-{i}" for i in range(20)]
    tracks = [*torcs.SPLIT["final"], *new]

    def res(times):
        return {t: {"why": "finished" if x else "stuck", "time": x} for t, x in zip(tracks, times)}  # fmt: skip

    stock = {t: {d: {"why": "finished", "time": v} for d, v in zip("abcd", (90, 100, 110, 120))} for t in tracks}  # fmt: skip
    slow = res([200] * 27)

    def says(ours, un=slow):
        return v2.verdict(ours, un, stock, new)["verdict"]

    assert says(res([95] * 5 + [115] * 2 + [95] * 14 + [115] * 6)) == "PASS"
    assert says(res([95] * 4 + [115] * 3 + [95] * 20)) == "FAIL"  # too few game tracks
    assert says(res([95] * 7 + [95] * 13 + [115] * 7)) == "FAIL"  # too few new tracks
    assert says(res([95] * 26 + [None])) == "FAIL"  # one not finished
    assert says(res([95] * 27), res([200] * 26 + [94])) == "FAIL"  # slower than before practice  # fmt: skip


def test_generated_tracks_are_the_same_every_time(tmp_path):
    """Inside tmp_path only: the generator also links the game's data two folders up."""
    made = []
    for x in "ab":
        road = tmp_path / x / "tracks" / "road"
        assert gen.write(5001, road) == "gen-5001"
        made.append((road / "gen-5001" / "gen-5001.xml").read_bytes())
    assert made[0] == made[1]
    assert not (tmp_path.parent / "data").is_symlink()
