"""Walking along paths, going to a chest marker, and fights that really hit something. Made-up worlds only, no game."""

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [
    str(ROOT / "devtools" / "outdoor_map" / "checks"),
    str(ROOT / "devtools" / "outdoor_map"),
]
import chest_compare as cc  # noqa: E402
import chest_marker as cm  # noqa: E402
import explore_live as ex  # noqa: E402
import modes_compare as mc  # noqa: E402
import path_compare as pc  # noqa: E402


def screen(x=None, y=None):
    full = np.random.default_rng(1).integers(0, 90, (720, 1280, 3), np.uint8)
    if x is not None:
        full[y - 13 : y + 13, x - 14 : x + 14] = cc.ICON[..., None]
    return full


def test_the_marker_is_found_in_the_view_and_never_in_the_party_list():
    assert cm.find(screen(700, 300), cc.ICON)[:2] == (700, 300)
    assert cm.find(screen(), cc.ICON) is None
    for x, y in ((1200, 300), (100, 100), (640, 695)):  # party list, small map, bottom
        assert cm.find(screen(x, y), cc.ICON) is None


def test_which_way_the_marker_means():
    assert abs(cm.bearing(640, 300)) < 1 and 15 < cm.bearing(900, 300) < 25
    assert (
        cm.bearing(1115, 300) == 80 and cm.bearing(125, 300) == -80
    )  # stopped at the side
    assert cm.bearing(700, 640) == 135  # behind her


def test_a_chest_that_cannot_be_reached_is_left_and_remembered(tmp_path):
    f = tmp_path / "m.jsonl"
    follow, full = cm.Follow(cc.ICON, f), screen(640, 300)
    assert follow.look(0.0, full, (0, 0), 90, True) is None  # one look is not enough
    assert round(follow.look(0.4, full, (0, 0), 90, True)) == 90
    assert np.allclose(follow.target((0, 0)), (cm.AHEAD_PX, 0))
    assert follow.look(41.0, full, (5, 0), 90, True) is None
    assert follow.count["given_up"] == 1
    again = cm.Follow(cc.ICON, f)  # the next run knows it too
    assert [again.look(t, full, (8, 0), 90, True) for t in (0.0, 0.4, 0.8)] == [
        None
    ] * 3
    far = [again.look(t, full, (200, 0), 90, True) for t in (2.0, 2.4)]
    assert far[1] is not None  # another chest, far from there


def test_danger_breaks_off_the_way_to_a_chest_without_giving_it_up():
    follow, full = cm.Follow(cc.ICON), screen(640, 300)
    follow.look(0.0, full, (0, 0), 0, True)
    follow.look(0.4, full, (0, 0), 0, True)
    assert follow.active and follow.look(0.8, full, (0, 0), 0, False) is None
    assert not follow.active and not follow.done


def test_her_own_arrow_does_not_cut_the_path_in_two():
    crop = np.full((192, 192, 3), (30, 112, 100), np.uint8)
    crop[:, 93:99] = (110, 160, 160)  # a path from north to south
    cv2.circle(crop, (96, 96), 9, (230, 200, 40), -1)  # her arrow lies on it
    # she came from the south; where the gap in the path is must not matter
    for top in (84, 87, 103):
        c = crop.copy()
        c[top : top + 4, 93:99] = (30, 112, 100)  # and a gap beside it
        behind = [(0.0, float(y)) for y in range(0, 90, 5)]
        step, end = ex.path_step(c, np.zeros(2), behind)
        assert step[1] < 0 and end[1] < -40, top


def test_with_paths_on_she_stays_on_the_path():
    was = pc.run(424, 60, {})
    now = pc.run(424, 60, {"paths": True})
    assert now["on_any"] >= 0.95 and now["on_any"] >= was["on_any"] and not now["wet_s"]


# berserker: world 465 since 2026-12-29; with the measured camera turn she meets no level 14 any more in 464 within the time
@pytest.mark.parametrize(
    "seed,mode,beaten", [(464, "exploration", [8]), (465, "berserker", [8, 14])]
)
def test_a_won_fight_means_the_enemy_is_really_beaten(seed, mode, beaten):
    r = mc.run(seed, mode, 150)
    assert r["beaten"][: len(beaten)] == beaten and r["survival"]["won"] == len(
        r["beaten"]
    )
    assert r["bad_fights"] == 0 and r["lowest_health"] > 0.5


def test_losing_sight_of_an_untouched_enemy_is_no_win():
    sys.path.append(str(ROOT / "devtools" / "survival"))
    import survival as sv

    def fight(touched, empty=None):
        m = sv.Survival(sv.Limits(fight_allowed=True, eyes_passed=True))
        foe = [sv.Enemy(0.0, 5.0, "small", 0.9)]
        seen = lambda t, foes: sv.Seen(t, 1.0, foes, ways_out=[0, 90, 180])  # noqa: E731
        t = 0.0
        while m.mode != sv.FIGHT:
            m.decide(seen(t := t + 0.3, foe))
        m.touched, m.nearly_empty = touched, empty
        while m.mode == sv.FIGHT:
            m.decide(seen(t := t + 0.3, []))
        return m.last_fight, len(m.mem.costs)

    assert fight(False) == ("no contact", 0)
    assert fight(True) == ("won", 1) == fight(None) == fight(True, True)
    assert fight(True, False) == ("gone", 0)  # half beaten and out of sight: no victory


@pytest.mark.parametrize("bar_after,hit", [(0.04, False), (0.02, True)])
def test_a_fight_after_an_attack_also_needs_proof_of_a_hit(bar_after, hit):
    """The enemy is in sight for three seconds after the first click, then gone; only a shorter bar proves a hit."""
    sys.path.append(str(ROOT / "devtools" / "survival"))
    import leave

    t, clicked = [0.0], []

    def sleep(s):
        t[0] += s

    def send(what, **_):
        if what == "click":
            clicked.append(t[0])
        return {"ok": True}

    def look():
        gone = clicked and t[0] - clicked[0] > 3.0
        half = (bar_after if clicked else 0.04) / 2
        boxes = [] if gone else [(0.5 - half, 0.3, 0.5 + half, 0.31)]
        return {"health": 0.9, "walking": True, "bars": [0.0] * len(boxes), "boxes": boxes, "short": []}  # fmt: skip

    f = leave.fight_back(look, send, lambda: t[0], sleep, 1, lambda: 0.0)
    assert f["end"] == "nobody left" and f["clicks"] and f["touched"] is hit


def test_levelup_mode_fights_like_berserker_and_keeps_the_safety_limits():
    import argparse

    import modes

    a = argparse.Namespace(items=False, room=3, paths=False, chest_marker=False)
    says = modes.apply(a, "levelup")
    assert (
        says["weaker_by"] == 5
        and a.room == 0
        and a.items
        and a.chest_marker
        and a.chests
    )
    assert not set(says["limits"]) & set(modes.KEEP)
