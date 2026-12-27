"""Extreme Tux Racer tools: numbers are read right, fish are found, and the final courses stay closed in practice."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

DIR = Path(__file__).resolve().parents[1] / "devtools" / "tuxracer"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"tux_{name}", DIR / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_clock_and_the_fish_count_are_read_from_the_picture():
    hud = _load("hud")
    h = hud.Hud()
    img = np.full((360, 640, 3), 120, np.uint8)
    for xs, digits in ((hud.TIME_X, (1, 2, 3, 4)), (hud.FISH_X, (0, 5, 7))):
        for x, d in zip(xs, digits):
            img[hud.TOP : hud.TOP + hud.H, x : x + hud.W] = h.mean[d][..., None]
    assert h.time(img) == 12 * 60 + 34 and h.fish(img) == 57
    assert h.time(np.full_like(img, 250)) is None  # a white picture is not a number


def test_a_fish_on_snow_is_seen_and_sky_is_not():
    eyes = _load("eyes")
    img = np.full((360, 640, 3), 235, np.uint8)
    img[:150] = (60, 90, 200)  # sky
    img[250:262, 400:430] = (60, 110, 190)  # a fish on the snow
    seen = eyes.fish(img)
    assert len(seen) == 1 and abs(seen[0][0] - (415 / 320 - 1)) < 0.02
    assert eyes.fish(np.full_like(img, 235)) == []


def test_the_final_courses_cannot_be_played_in_practice():
    r = subprocess.run([sys.executable, str(DIR / "play.py"), "--course", "quiet_river", "--player", "straight"],
                       capture_output=True, text=True)  # fmt: skip
    if "No module named" in r.stderr:
        pytest.skip("needs the screen tools")
    assert r.returncode != 0 and "final" in r.stderr
    text = (DIR / "learn.py").read_text(encoding="utf-8")
    practice = text[text.index("PRACTICE = (") : text.index(")", text.index("PRACTICE = ("))]  # fmt: skip
    for course in ("frozen_river", "path_of_daggers", "milos_castle", "challenge_one", "quiet_river", "in_search_of_vodka"):  # fmt: skip
        assert course not in practice
