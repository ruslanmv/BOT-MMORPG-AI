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


def test_only_checked_chests_may_be_opened(tmp_path):
    import json

    import prompts

    rng = np.random.default_rng(1)

    def row(chest):
        im = np.full((48, 320, 3), 40, np.uint8)
        if chest:
            cv2.rectangle(im, (55, 15), (77, 33), (240, 240, 240), 2)
            cv2.circle(im, (66, 24), 4, (240, 240, 240), -1)
        else:
            cv2.line(im, (55, 20), (77, 28), (240, 240, 240), 2)
        return np.clip(im + rng.integers(0, 9, im.shape), 0, 255).astype(np.uint8)

    for name in ("kinds", "chest", "other", "few"):
        (tmp_path / name).mkdir()
    cv2.imwrite(str(tmp_path / "kinds" / "chest.png"), row(True)[11:37, 49:81])
    for i in range(30):
        cv2.imwrite(str(tmp_path / "chest" / f"{i}.png"), row(True))
        cv2.imwrite(str(tmp_path / "other" / f"{i}.png"), row(False))
    kinds = detect.load_kinds(tmp_path / "kinds")
    args = [
        "check",
        "--kinds",
        str(tmp_path / "kinds"),
        "--other",
        str(tmp_path / "other"),
        "--chest",
    ]
    assert not prompts.checked(tmp_path / "kinds", kinds)
    assert prompts.main([*args, str(tmp_path / "few")]) == 1
    assert prompts.main([*args, str(tmp_path / "chest")]) == 0
    assert prompts.checked(tmp_path / "kinds", kinds) == {
        "chest"
    }  # items need their own pictures
    assert not prompts.checked(
        tmp_path / "kinds", kinds | {"chest2": kinds["chest"]}
    )  # other icons: a new check
    assert (
        json.loads((tmp_path / "kinds" / "checked.json").read_text())["others_pressed"]
        == 0
    )
    assert [
        prompts.take(k) for k in ("talk", None, "never_item", "chest_big", "item")
    ] == ["", "", "", "chest", "item"]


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


def test_one_wrong_panel_keeps_everything_unpressed(tmp_path):
    import prompts

    def row(colour):
        im = np.full((48, 320, 3), 40, np.uint8)
        cv2.circle(im, (66, 24), 10, colour, -1)
        return im

    for name in ("item", "other", "bad"):
        (tmp_path / name).mkdir()
    for i in range(30):
        cv2.imwrite(str(tmp_path / "item" / f"{i}.png"), row((40, 40, 220)))
        cv2.imwrite(str(tmp_path / "other" / f"{i}.png"), row((230, 230, 230)))
        cv2.imwrite(
            str(tmp_path / "bad" / f"{i}.png"),
            row((40, 40, 220) if i == 7 else (230, 230, 230)),
        )
    assert prompts.check({}, tmp_path / "other", item=tmp_path / "item")["item"]["pass"]
    s = prompts.check({}, tmp_path / "bad", item=tmp_path / "item")
    assert s["others_pressed"] == 1 and not s["item"]["pass"] and not s["chest"]["pass"]


def test_first_find_before_first_map_save(tmp_path):
    import prompts

    path = tmp_path / "memory" / "main.finds.jsonl"
    prompts.Finds(path).note("item", (10, 10))
    assert prompts.Finds(path).all[0]["kind"] == "item"
    assert not path.with_name(path.name + ".part").exists()


def test_finds_are_kept_once_per_spot_and_remember_the_press(tmp_path):
    import prompts

    f = prompts.Finds(tmp_path / "mem.finds.jsonl")
    f.note(
        "chest",
        (10, 10),
        row=np.zeros((48, 320, 3), np.uint8),
        rows=tmp_path / "run1" / "prompts",
    )
    f.note("chest", (12, 11), pressed=True)  # the same spot
    f.note("item", (12, 11))
    again = prompts.Finds(tmp_path / "mem.finds.jsonl").all
    assert (
        [x["kind"] for x in again] == ["chest", "item"]
        and again[0]["pressed"]
        and not again[1]["pressed"]
    )
    assert (tmp_path / again[0]["row"]).exists() and "row" not in again[1]
