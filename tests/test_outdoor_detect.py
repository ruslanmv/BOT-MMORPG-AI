"""Stuck and wall detection on made-up walks."""

import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import detect  # noqa: E402


def _scene(shift=0, seed=0):
    rng = np.random.default_rng(seed)
    big = cv2.resize(
        rng.integers(0, 255, (40, 80, 3), np.uint8),
        (400, 180),
        interpolation=cv2.INTER_CUBIC,
    )
    return big[:, shift : shift + 160].copy()


def _walk(speed_px_s, scene_moves, n=8, hz=5):
    w = detect.Walk()
    for i in range(n):
        w.add(i / hz, (0, -speed_px_s * i / hz), _scene(i * 6 if scene_moves else 0))
    return w.judge()


def test_a_free_walk_is_not_stuck():
    r = _walk(4.0, True)
    assert not r["stuck"] and not r["wall"] and r["moved_px"] > 4


def test_walking_against_a_wall():
    r = _walk(0.2, False)
    assert r["stuck"] and r["wall"] and r["why"] == "walking against a wall"


def test_stuck_while_the_view_moves_is_not_a_wall():
    r = _walk(0.2, True)
    assert r["stuck"] and not r["wall"]


def test_nothing_is_decided_on_too_little_walking_or_without_a_minimap():
    w = detect.Walk()
    w.add(0.0, (0, 0), _scene())
    w.add(0.2, (0, 0), _scene())
    assert w.judge()["why"] == "not enough walking to judge"
    w = detect.Walk()
    for i in range(8):
        w.add(i / 5, None, _scene())
    assert (
        w.judge()["why"] == "the minimap could not be read" and not w.judge()["stuck"]
    )


def test_the_slowest_free_step_seen_live_is_not_stuck():
    # 2026-12-27: free 1.5-second steps moved 2.5 px and more; blocked ones 0.5-1.2 px
    assert not _walk(2.5 / 1.5, True)["stuck"] and _walk(1.2 / 1.5, False)["stuck"]


def test_a_wall_blocks_that_way_from_near_there_only():
    b = detect.Blocked()
    b.add((10, 10), 45)
    assert (
        b.blocked((12, 9), 60)
        and not b.blocked((12, 9), 180)
        and not b.blocked((60, 60), 45)
    )


def test_one_whole_step_is_judged_the_same_way():
    assert detect.judge_step(0.5, 1.5, _scene(0), _scene(0))["wall"]
    assert not detect.judge_step(6.0, 1.5, _scene(0), _scene(30))["stuck"]
    assert (
        detect.judge_step(None, 1.5, None, None)["why"]
        == "the minimap could not be read"
    )


def test_an_enemy_health_bar_is_found_and_red_scenery_is_not():
    im = np.full((720, 1280, 3), (90, 140, 60), np.uint8)
    cv2.rectangle(
        im, (765, 251), (813, 255), (80, 90, 255), -1
    )  # the bar of a hilichurl (BGR, hue 0)
    cv2.circle(im, (300, 400), 40, (60, 60, 230), -1)  # a big red flower: not a bar
    cv2.rectangle(
        im, (1100, 300), (1160, 304), (80, 90, 255), -1
    )  # in the party list at the right edge: HUD
    assert detect.enemy_bars(im) == [(765, 251, 49, 5)]


def test_the_f_key_is_found_right_of_the_middle_and_nowhere_else():
    im = np.full((720, 1280, 3), (90, 140, 60), np.uint8)
    assert detect.f_prompt(im) is None
    key = cv2.cvtColor(detect._KEY, cv2.COLOR_GRAY2BGR)
    im[330 : 330 + key.shape[0], 760 : 760 + key.shape[1]] = key
    at = detect.f_prompt(im)
    assert at is not None and abs(at[0] - 775) <= 2 and abs(at[1] - 345) <= 2
    assert detect.prompt_crop(im, at).shape[0] == 48


def test_a_known_icon_on_the_panel_is_named_and_an_unknown_one_is_not(tmp_path):
    crop = np.full((48, 320, 3), 40, np.uint8)
    cv2.rectangle(crop, (55, 15), (77, 33), (240, 240, 240), 2)
    cv2.circle(crop, (66, 24), 4, (240, 240, 240), -1)
    icon = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)[11:37, 49:81]
    cv2.imwrite(str(tmp_path / "chest.png"), icon)
    kinds = detect.load_kinds(tmp_path)
    assert detect.prompt_kind(crop, kinds) == "chest"
    other = np.full((48, 320, 3), 40, np.uint8)
    cv2.line(other, (55, 20), (77, 28), (240, 240, 240), 2)
    assert (
        detect.prompt_kind(other, kinds) is None
        and detect.load_kinds(tmp_path / "missing") == {}
    )


def test_a_colourful_picture_is_an_item_and_a_never_icon_always_wins(tmp_path):
    crop = np.full((48, 320, 3), 40, np.uint8)
    cv2.circle(crop, (66, 24), 10, (40, 40, 220), -1)  # a red apple
    assert detect.prompt_kind(crop, {}) == "item"
    talk = np.full((48, 320, 3), 40, np.uint8)
    cv2.ellipse(
        talk, (66, 22), (11, 8), 0, 0, 360, (240, 240, 240), 2
    )  # a white speech bubble: nothing known
    assert detect.prompt_kind(talk, {}) is None
    cv2.imwrite(
        str(tmp_path / "never_talk.png"),
        cv2.cvtColor(talk, cv2.COLOR_BGR2GRAY)[11:37, 49:81],
    )
    assert detect.prompt_kind(talk, detect.load_kinds(tmp_path)) == "never_talk"
