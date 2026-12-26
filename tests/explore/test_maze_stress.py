"""Explore engine: the stress tool agrees with the plain simulation, and its made-up eye mistakes do what they say."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "devtools/explore"))
import maze_simulate as simulate  # noqa: E402
import maze_stress as stress  # noqa: E402
from maze import Maze  # noqa: E402


def test_with_perfect_eyes_it_is_the_plain_simulation():
    for seed in range(31001, 31013):
        for block in (False, True):
            plain, mine = simulate.run(seed, True, block), stress.go(seed, block)
            if "skip" in plain:
                assert mine is None
                continue
            assert (mine["end"] == "arrived") == plain["reached"]
            assert mine["met"] == plain["blocked_met"]


def test_the_made_up_eye_mistakes():
    m = Maze(31001)
    c = m.crossings[0]

    def eyes(**kw):
        return stress.Noisy(m, np.random.default_rng(0), **kw).openings(c)

    true = eyes()
    assert len(true) >= 3
    assert eyes(miss=1.0) == [] and eyes(false=1.0) == [0, 1, 2, 3]
    one = sum(len(eyes(miss=0.5)) for _ in range(1))
    assert set(eyes(miss=0.5, glances=8)) <= set(true) and one <= len(true)


def test_rerouting_is_counted_where_the_block_was_met_and_final_seeds_are_refused():
    r = stress.row("a way is blocked", range(31001, 31021), block=True)
    assert (
        0 < r["met_the_block"] <= r["of"]
        and r["reached_after_meeting_it"] <= r["met_the_block"]
    )
    assert r["reached"] + r["gave_up"] + r["out_of_time"] == r["of"]
    with pytest.raises(SystemExit):
        stress.go(37001)


def test_eyes_that_miss_ways_do_not_stop_it():
    r = stress.row("strict", range(31001, 31121), miss=0.05, walk_look=True)
    assert (
        r["gave_up"] == 0 and r["reached"] >= 0.75 * r["of"]
    )  # it was 21 of 100 before it looked again
