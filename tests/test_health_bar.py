"""Drink a potion: reads the bar the player showed, presses the chosen key, and never guesses."""

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import health_bar as hb
from bot_mmorpg.plugins.gameplay import run_mine as rm

GOLD, RED, GREEN, DARK = (200, 160, 60), (200, 30, 20), (40, 190, 50), (35, 35, 38)
BOX = (0.045, 0.035, 0.36, 0.09)  # drawn loosely, golden frame included


def game(share, colour=RED, text=True, back=90):
    img = np.full((720, 1280, 3), back, np.uint8)
    img[28:62, 60:460] = GOLD
    img[33:57, 66:454] = DARK
    img[33:57, 66 : 66 + round(388 * share)] = colour
    if text:  # "1200 / 1200" in white over the bar
        for x in range(220, 300, 8):
            img[40:50, x : x + 3] = 255
    return img


@pytest.mark.parametrize("share", [1.0, 0.75, 0.5, 0.25, 0.1])
def test_it_reads_the_bar_with_frame_and_numbers(share):
    bar = hb.learn(game(1.0), BOX)
    assert abs(hb.level(game(share), bar) - share) <= 0.03
    # many games change green to red when health gets low
    green = hb.learn(game(1.0, GREEN), BOX)
    assert abs(hb.level(game(share, RED), green) - share) <= 0.03


def test_no_bar_to_see_is_not_low_health():
    p = hb.Potion({**hb.learn(game(1.0), BOX), "key": "5"})
    for i in range(100):
        assert p.step(np.zeros((720, 1280, 3), np.uint8), i / 10) is False
    assert p.now is None and p.drunk == 0


def test_a_box_without_a_full_bar_is_refused():
    for img in (np.zeros((720, 1280, 3), np.uint8), game(0.4)):
        with pytest.raises(ValueError):
            hb.learn(img, BOX)
    with pytest.raises(ValueError):
        hb.learn(game(1.0), (0.1, 0.1, 0.101, 0.2))


def test_it_waits_between_potions_and_stops_when_they_do_not_help():
    p = hb.Potion({**hb.learn(game(1.0), BOX), "key": "5"})
    assert not any(p.step(game(0.8), i / 10) for i in range(50))
    assert not p.step(game(0.3), 5.0)  # one odd picture is not enough
    at = [t / 10 for t in range(51, 900) if p.step(game(0.3), t / 10)]
    assert len(at) == hb.NO_HELP and min(b - a for a, b in zip(at, at[1:])) >= hb.WAIT_S
    assert p.empty
    p.step(game(0.9), 91)  # healed by the player: potions may work again
    assert not p.empty


def test_show_me_keeps_one_picture_then_only_numbers(tmp_path):
    class Eyes:
        full = game(1.0)

        def look(self):
            return object()

    s = hb.ShowMe(tmp_path, eyes=lambda w: Eyes(), sleep=lambda t: None)
    with pytest.raises(ValueError):
        s.keep(BOX, "5", 0.5)
    s.start("My MMO")
    s._thread.join(5)
    assert s.about("My MMO")["picture"].startswith("data:image/jpeg;base64,")
    with pytest.raises(ValueError):
        s.keep(BOX, "F9", 0.5)  # the stop key is never a potion key
    s.keep(BOX, "5", 0.5)
    about = s.about("my  mmo")
    assert about["saved"] == {"key": "5", "at": 0.5} and "picture" not in about
    assert [f.name for f in tmp_path.rglob("*.*")] == ["health_bars.json"]
    assert not set(hb.KEYS) & (set(rm.STOP_KEYS) | {"W", "A", "S", "D"})
    assert all(k in rm.SCAN for k in hb.KEYS)  # each of them can be pressed
