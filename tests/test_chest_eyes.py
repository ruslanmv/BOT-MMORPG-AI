"""Pictures of chests that label themselves: the right place in the picture, and nothing written when it was out of view."""

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "chest_eyes"))
import looks as lk  # noqa: E402

FULL = np.zeros((90, 160, 3), np.uint8)


def rows(k):
    return [json.loads(x) for x in k.log.read_text().splitlines()] if k.log.exists() else []  # fmt: skip


def test_way_and_picture_place_fit_together():
    assert lk.way_to((0, 0), (0, -5)) == 0 and lk.way_to((0, 0), (5, 0)) == 90
    assert lk.across(10, 10, 90) == 0.5 and lk.across(200, 10, 90) is None
    assert lk.across(350, 10, 90) < 0.5 < lk.across(30, 10, 90)  # over north, too
    for way in range(0, 360, 7):
        for cam in range(0, 360, 31):
            x = lk.across(way, cam, 80)
            assert x is None or abs(lk.turn(lk.way_of(x, cam, 80), way)) < 1e-6


def test_the_looks_before_a_chest_are_labelled(tmp_path):
    with pytest.raises(ValueError, match="private"):
        lk.Looks(tmp_path, "a", 90)
    k = lk.Looks(tmp_path / ".dev-data", "a", 90)
    for t in range(12):  # walks north to a chest at (0, -24), looks away once
        k.look(t, FULL, 180 if t == 3 else 0, (0, -2 * t))
    assert (
        k.found("chest", 12, (0, -24)) == 10
    )  # not the look away, not the one 2 px in front of it
    r = rows(k)
    assert {x["label"] for x in r} == {"chest"} and all(x["x"] == 0.5 for x in r)
    assert r[0]["away"] == 24 and r[-1]["err"] > r[0]["err"]  # near: less sure where
    assert k.found("chest", 13, (1, -25)) == 0  # the same chest


def test_none_only_far_from_every_find(tmp_path):
    k = lk.Looks(tmp_path / ".dev-data", "a", 90, none_each=4)
    for t in range(200):
        k.look(t, FULL, 0, (t, 0))
    k.found("chest", 200, (200, 0))
    k.close()
    none = [x for x in rows(k) if x["label"] == "none"]
    assert 0 < len(none) <= 4 and all(x["t"] < 140 for x in none)


def test_a_minute_of_looks_and_no_more(tmp_path):
    k = lk.Looks(tmp_path / ".dev-data", "a", 90)
    for t in range(500):
        k.look(t * 0.3, FULL, 0, (0, 0))
    assert len(k.kept) <= lk.KEEP_S / lk.EVERY_S + 1
