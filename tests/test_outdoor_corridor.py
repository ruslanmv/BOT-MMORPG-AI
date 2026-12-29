"""Offline steering design fixtures. No game, model or private recordings."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_obstacles")
)
from corridor import Scan  # noqa: E402


def advice(left, centre, right):
    return {
        "ways": {
            offset: {"closed": score, "says_closed": score > 0.5}
            for offset, score in zip((-45, 0, 45), (left, centre, right))
        }
    }


FREE = advice(0.1, 0.1, 0.1)
ROCK = advice(0.1, 0.95, 0.1)


def sweep(scan, picture=ROCK, t=0, at=(0, 0), camera=0, goal=0, excluded=()):
    for i, delta in enumerate((-15, -15, 15, 15, 0, 0)):
        result = scan.suggest(
            t + i / 5, at, (camera + delta) % 360, picture, goal, excluded=excluded
        )
    return result


@pytest.mark.parametrize(
    "picture,expected",
    [
        (advice(0.1, 0.9, 0.9), 315),
        (advice(0.9, 0.9, 0.1), 45),
        (FREE, 0),
        (advice(0.9, 0.9, 0.9), None),
        (advice(0.3, 0.3, 0.3), None),
    ],
)
def test_gap_location(picture, expected):
    assert sweep(Scan(), picture) == expected


def test_repeated_static_frames_never_give_width_or_fake_confirmation():
    scan = Scan()
    for i in range(8):
        assert scan.suggest(i, (0, 0), 0, FREE, 0, excluded=[]) is None
    scan = Scan()
    for t, cam in enumerate((-15, 15, 0)):
        for _ in range(2):
            assert scan.suggest(t, (0, 0), cam, FREE, 0, excluded=[]) is None


def test_one_blocked_flank_or_external_veto_beats_open_centre():
    scan = Scan()
    scan.suggest(0, (0, 0), 345, ROCK, 0, excluded=[])
    assert sweep(scan, FREE, t=0.1) != 0
    assert sweep(Scan(), ROCK, excluded=[315, 60]) is None
    assert sweep(Scan(), FREE, excluded=None) is None


def test_reject_stale_views_position_drift_and_bad_scores():
    scan = Scan()
    assert sweep(scan, FREE) == 0
    assert scan.suggest(5, (0, 0), 0, FREE, 0, excluded=[]) is None
    assert sweep(scan, FREE, t=6) == 0
    assert scan.suggest(8, (3, 0), 0, FREE, 0, excluded=[]) is None
    assert sweep(scan, FREE, t=9) == 0
    for bad in (None, advice(0, math.nan, 0)):
        assert scan.suggest(scan.last + 0.1, (0, 0), 0, bad, 0, excluded=[]) is None
        assert scan.suggest(scan.last + 0.1, (0, 0), 0, FREE, 0, excluded=[]) is None


def test_repeat_nearby_avoids_confirmed_approach_until_expiry():
    scan = Scan()
    assert sweep(scan, FREE, camera=345, goal=345) == 345
    scan.reject((0, 0), 345)
    assert sweep(scan, FREE, t=2, at=(4, 0), camera=345, goal=345) in (300, 30)
    assert sweep(scan, FREE, t=4, at=(20, 0), camera=345, goal=345) == 345
    assert sweep(scan, FREE, t=50, camera=345, goal=345) == 345


def test_with_equal_open_sides_do_not_flip_with_small_goal_errors():
    scan = Scan()
    goals = [359, 1, 359, 1, 359, 1]
    fresh = [sweep(Scan(), goal=g) for g in goals]
    stable = [sweep(scan, goal=g, t=i * 1.1) for i, g in enumerate(goals)]
    assert fresh == [315, 45] * 3
    assert stable == [315] * 6
    # A safety veto takes precedence over the tie-breaker.
    assert sweep(scan, t=7, excluded=[315]) == 45


def test_misaligned_views_or_a_single_frame_do_not_fill_the_gap():
    scan = Scan()
    for i, cam in enumerate((351, 351, 9, 9, 0, 0)):
        assert scan.suggest(i / 5, (0, 0), cam, FREE, 0, excluded=[]) is None
    scan = Scan()
    for i, cam in enumerate((345, 345, 15, 15, 0)):
        assert scan.suggest(i / 5, (0, 0), cam, FREE, 0, excluded=[]) is None


def test_replayed_ways_respect_the_model_flag_even_with_small_scores():
    picture = {"ways": {str(k): dict(v) for k, v in FREE["ways"].items()}}
    picture["ways"]["0"]["says_closed"] = True
    assert sweep(Scan(), picture, excluded=[315]) == 45
    assert sweep(Scan(), {"ways": {}}) is None
