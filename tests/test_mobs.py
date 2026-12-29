"""The red "an enemy noticed you" mark, on drawn pictures (no game pictures in the repository)."""

import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "devtools" / "attack_warning")]
import mobs  # noqa: E402

RED = (114, 93, 251)
BRACKET = np.array(
    [[-9, -11], [-2, -6], [-5, 6], [15, 6], [16, 11], [-16, 11], [-9, -4]]
)
SQUARE = np.array([[2, -5], [13, -5], [10, 4], [-1, 4]])


def picture(ways=(), size=(1280, 720), far=0.472):
    w, h = size
    r = np.random.default_rng(1)
    im = r.integers(60, 150, (h, w, 3)).astype(np.uint8)
    ring, k = mobs.Ring(), h / 720
    for deg in ways:
        a = math.radians(deg)
        at = (
            ring.x * w + far * h * math.sin(a),
            ring.y * h - far * h * math.cos(a) * ring.flat,
        )
        for part in (BRACKET, SQUARE):
            cv2.fillPoly(im, [np.round(part * k + at).astype(np.int32)], RED)
    return im


@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)])
@pytest.mark.parametrize("way", [0, 60, 120, 180, -90])
def test_finds_the_mark_and_where_it_points(way, size):
    (found,) = mobs.find(picture([way], size))
    assert mobs.apart(found[0], way) < 6


def test_the_marks_measured_in_the_game_lie_on_the_ring():
    ring = mobs.Ring()
    for x, y in ((0.279, 0.693), (0.253, 0.62), (0.751, 0.611), (0.313, 0.754), (0.684, 0.757), (0.752, 0.598)):  # fmt: skip
        far = math.hypot((x - ring.x) * 16 / 9, (y - ring.y) / ring.flat)
        assert ring.inner < far < ring.outer and abs(far - 0.472) < 0.006


def test_a_mark_shape_off_the_ring_is_something_else():
    assert mobs.find(picture([90], far=0.36)) == []  # fire near her, a pink sleeve
    assert len(mobs.find(picture([90], far=0.36), mobs.WIDE)) == 1  # for measuring


def test_other_red_things_are_not_marks():
    im = picture()
    cv2.rectangle(im, (600, 300), (700, 306), (60, 60, 250), -1)  # a health bar
    cv2.circle(im, (560, 400), 12, (40, 120, 250), -1)  # fire
    cv2.rectangle(im, (720, 430), (745, 450), RED, -1)  # a filled block
    cv2.circle(im, (640, 330), 3, RED, -1)  # a small flower
    assert mobs.find(im) == []


def test_mobs_stay_where_they_are_when_the_camera_turns():
    m = mobs.Mobs(mobs.Ring(measured=True))
    m.look(0.0, picture([150]), cam=0)
    assert not m.near(0.0)  # one look alone is not believed
    m.look(0.2, picture([150]), cam=0)
    (mob,) = m.near(0.2)
    assert mobs.apart(mob.way, 150) < 6 and mobs.apart(m.marker(0.2, 0), 150) < 6
    m.look(0.6, picture([60]), cam=90)  # she turned: the same one
    assert len(m.near(0.6)) == 1 and mobs.apart(m.marker(0.6, 90), 60) < 6
    m.look(4.0, picture(), cam=90)
    assert len(m.near(4.0)) == 1 and m.marker(4.0, 90) is None  # remembered, not fresh
    m.look(7.0, picture(), cam=90)
    assert not m.near(7.0)


def test_two_mobs_and_a_bar_are_counted_apart():
    m = mobs.Mobs()
    for t in (0.0, 0.2):
        m.look(t, picture([-90, 170]), cam=0, bars=[10.0])
    assert sorted(x.by for x in m.near(0.2)) == ["bar", "mark", "mark"]
    assert (
        m.marker(0.2, 0) is None
    )  # not measured in the game yet: nobody may act on it
