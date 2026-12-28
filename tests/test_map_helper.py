"""The helper that scrolls a game's big map and remembers it (made-up maps, no game)."""

import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "map_helper"))  # fmt: skip
import made_up_maps as u  # noqa: E402
import map_helper as mh  # noqa: E402


@pytest.fixture(scope="module")
def game():
    return u.Game(3, 2600, 1800)


def helper(game, folder):
    game.open()
    a = mh.Atlas(folder, mh.Look(find=game.find))
    return a, mh.Scroller(a, game.drag, game.shot, game.wait)


def test_how_far_the_map_moved_or_dont_know(game):
    look = mh.Look()
    game.open()
    a = mh.grey(game.shot(), look)
    game.at = game.at + (310, -120)
    b = mh.grey(game.shot(), look)
    assert mh.shift(a, b) == pytest.approx((-310, 120), abs=2.5)
    assert mh.shift(a, b, (-290, 100)) == pytest.approx((-310, 120), abs=2.5)
    assert mh.shift(a, b, (300, 0)) == pytest.approx((-310, 120), abs=2.5)  # wrong guess  # fmt: skip
    other = mh.grey(u.Game(8, 2600, 1800).shot(), look)
    assert mh.shift(a, other) is None
    assert mh.shift(a, np.full_like(a, 120)) is None


def test_look_around_then_come_back_another_day(game, tmp_path):
    a, s = helper(game, tmp_path)
    assert s.open()["ok"]
    start = game.at.copy()
    r = s.survey(most=60)
    assert r["done"]
    real = np.array([q for q, _ in game.marks]) - start
    found = sum(any(np.hypot(*(q - m["at"])) < 12 for m in a.marks) for q in real)
    assert found >= 0.93 * len(real)
    assert a.walls["left"] == pytest.approx(640 - start[0], abs=8)
    a.save()
    # the next day, from another place
    game.her = np.array([1900.0, 1300.0])
    b, s = helper(game, tmp_path)
    assert s.open()["at"] == pytest.approx(game.at - start, abs=5)
    far = max(b.marks, key=lambda m: np.hypot(*(np.array(m["at"]) - b.at)))
    r = s.bring(far["at"])
    assert r["ok"] and 90 <= r["x"] <= 1170 and 90 <= r["y"] <= 630
    assert np.hypot(*(game.at + (r["x"] - 640, r["y"] - 360) - start - far["at"])) < 6
    r = s.bring([99999, 0])
    assert not r["ok"] and r["drags"] < 14


def test_it_stops_when_the_map_is_gone(game, tmp_path):
    a, s = helper(game, tmp_path)
    s.open()
    s.shot = lambda: None
    assert s.bring([900, 0])["why"] == "the map is not on the screen"
    assert not s.open()["ok"]


def test_marks_that_are_not_there_go_and_names_stay(tmp_path):
    marks = [(300, 300, "checkpoint"), (700, 400, "statue")]
    a = mh.Atlas(tmp_path, mh.Look(find=lambda img: marks))
    a.at = np.zeros(2)
    assert a.note(None) == 2
    a.marks[1]["name"] = "Quiet Hill"
    marks.pop(0)
    for _ in range(3):
        a.note(None)
    assert [m["name"] for m in a.marks] == ["Quiet Hill"]
    assert a.named("quiet hill")["at"] == [60.0, 40.0]
    assert a.nearest([0, 0], kinds=("checkpoint",)) is None
    assert a.nearest([0, 0], but=[(60, 40)]) is None
    marks[:] = [(700, 400, "statue")]
    s = mh.Scroller(a, None, lambda: np.zeros((720, 1280, 3), np.uint8))
    assert s.bring_mark(a.marks[0])["ok"]
    marks[:] = [(760, 400, "statue"), (700, 400, "checkpoint")]
    assert s.bring_mark(a.marks[0])["why"] == "no checkpoint there now"


def test_another_map_onto_this_one():
    dice = np.random.default_rng(1)
    p = dice.uniform(-100, 100, (6, 2))
    f0 = {"size": 0.4, "turn": 15.0, "move": [30.0, -8.0]}
    pairs = [(q, mh.there(f0, q) + dice.normal(0, 0.5, 2)) for q in p * 4]
    f = mh.fit(pairs)
    assert f["size"] == pytest.approx(0.4, abs=0.01) and f["turn"] == pytest.approx(15, abs=1)  # fmt: skip
    assert f["error"] < 3
    assert mh.back(f, mh.there(f, (55, -20))) == pytest.approx((55, -20))
    assert mh.fit(pairs[:3]) is None
    assert mh.fit([((0, 0), (0, 0))] * 8) is None  # she stood still
