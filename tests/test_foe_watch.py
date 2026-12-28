"""Watching who is around during a walk: it writes down, never acts, and never stops the walk."""

import json
import sys
import types
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import foe_watch as fw  # noqa: E402

PICTURE = np.zeros((720, 1280, 3), np.uint8)


class Foes:
    def __init__(self, broken=False):
        self.ms, self.why_not, self.broken, self.t = {"mark": 30.0}, {}, broken, 0.0

    def look(self, now, full, cam, health, walking):
        if self.broken:
            raise ValueError("bad picture")
        self.t = now

    def near(self, now, hints):
        return [types.SimpleNamespace(way=-90.0, by={"mark": self.t}, trusted=False)]


def test_rows_once_a_second_and_pictures_three_seconds_apart(tmp_path):
    w = fw.FoeWatch(tmp_path, Foes())
    for i in range(20):
        w.look(i * 0.5, PICTURE, 10, 0.9, True)
    rows = [json.loads(x) for x in (tmp_path / "foes.jsonl").read_text().splitlines()]
    assert len(rows) == 10 and rows[0]["foes"][0]["way"] == 270
    assert not rows[0]["foes"][0]["counts"]
    assert len(list((tmp_path / "foes").glob("*.jpg"))) == w.pictures == 4
    assert w.says()["seen_by"] == {"mark": 10} and w.says()["ms"] == 30


def test_a_broken_finder_says_so_and_is_left_alone(tmp_path):
    w = fw.FoeWatch(tmp_path, Foes(broken=True))
    w.look(0.0, PICTURE, 0, 1.0, True)
    w.look(1.0, PICTURE, 0, 1.0, True)
    assert w.says()["looks"] == 1 and "bad picture" in w.says()["broken"]


def test_the_real_finders_start_without_a_game(tmp_path):
    w = fw.FoeWatch(tmp_path)
    w.look(0.0, PICTURE, 0, 1.0, True)
    assert not w.broken and w.says()["mark_pictures"] == 0
