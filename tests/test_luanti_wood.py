"""Luanti wood player (devtools/luanti_wood): geometry, the hand-written rule, and what the player may know."""

import re
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "devtools" / "luanti_wood"
sys.path.insert(0, str(HERE))

import player as pl
import record as rec


class FakeGame:
    """Records what the player presses; it has no cmd(): the player must never need the development mod."""

    def __init__(self):
        self.down, self.moves = set(), []

    def key_down(self, k):
        self.down.add(k)

    def key_up(self, k):
        self.down.discard(k)

    def button(self, n, press):
        self.down.add("punch") if press else self.down.discard("punch")

    def mouse(self, dx, dy):
        self.moves.append((dx, dy))


def view(kind_at=None, dist=30.0):
    """A synthetic answer of the eyes: everything solid ground/sky, plus (rows, cols, distance) patches of trunk."""
    P = np.full((5, pl.ROWS, pl.COLS), 0.01)
    P[pl.SOLID, 9:], P[pl.SKY, :9] = 0.95, 0.95
    D = np.full((pl.ROWS, pl.COLS), dist)
    for rows, cols, d in kind_at or []:
        P[:, rows, cols] = 0.01
        P[pl.TRUNK, rows, cols] = 0.95
        D[rows, cols] = d
    return P, D


def make(monkeypatch=None):
    g = FakeGame()
    p = pl.WoodPlayer.__new__(pl.WoodPlayer)
    import types

    fake = types.ModuleType("eyes")
    fake.look = lambda eyes, rgb: eyes["now"]
    old = sys.modules.get("eyes")
    sys.modules["eyes"] = fake
    try:
        eyes = {"now": view()}
        p.__init__(g, eyes)
    finally:
        if old is not None:
            sys.modules["eyes"] = old
        else:
            del sys.modules["eyes"]
    return g, p, eyes


RGB = np.zeros((360, 640, 3), np.uint8)


def test_cells_point_where_the_game_draws_them():
    az, el = pl.cell_angles(0)
    assert az[9, 31] == pytest.approx(51.3, abs=1.0) and az[9, 0] == pytest.approx(
        -51.3, abs=1.0
    )
    assert el[0, 16] > 30 and el[17, 16] < -30
    az, el = pl.cell_angles(
        30
    )  # looking 30 degrees down: the middle of the picture is 30 degrees below the horizon
    assert el[8:10, 15:17].mean() == pytest.approx(-30, abs=0.5)


def test_walks_to_a_tree_on_the_right_and_punches_it_when_near():
    g, p, eyes = make()
    eyes["now"] = view([(slice(4, 13), slice(24, 26), 12.0)])
    p.step(RGB, 0.0)
    assert p.mode == "walk to tree" and p.hand.want[0] > 25  # turns right
    p.hand.yaw = p.hand.want[0]
    eyes["now"] = view([(slice(4, 13), slice(15, 17), 8.0)])
    p.step(RGB, 0.1)
    assert "w" in g.down and "punch" not in g.down
    eyes["now"] = view([(slice(0, 16), slice(12, 20), 1.9)])
    p.step(RGB, 0.2)
    p.hand.yaw, p.hand.pitch = p.hand.want
    p.step(RGB, 0.3)
    assert p.mode == "punch" and g.down == {"punch"}


def test_commits_to_a_log_through_one_bad_look():
    g, p, eyes = make()
    near = view([(slice(0, 16), slice(12, 20), 1.9)])
    eyes["now"] = near
    for i in range(4):
        p.step(RGB, i / 10)
        p.hand.yaw, p.hand.pitch = p.hand.want
    assert "punch" in g.down
    eyes["now"] = view()  # one blink of the model must not restart the 3.5-second punch
    p.step(RGB, 0.5)
    assert "punch" in g.down
    for i in range(6, 11):  # the log is really gone: let go
        p.step(RGB, i / 10)
    assert "punch" not in g.down


def test_looks_all_around_when_it_sees_no_tree_then_walks_on():
    _g, p, eyes = make()
    eyes["now"] = view()
    turned = set()
    for i in range(40):
        p.step(RGB, i / 10)
        turned.add(round(p.hand.want[0]))
        p.hand.yaw, p.hand.pitch = p.hand.want
        if p.mode == "explore":
            break
    assert p.mode == "explore" and max(turned) >= 315


def test_logs_out_of_reach_are_not_targets():
    _g, p, eyes = make()
    P, D = view(
        [(slice(0, 3), slice(15, 17), 9.0)]
    )  # a trunk piece high up, only 9 blocks away
    p.hand.pitch = -20.0
    eyes["now"] = (P, D)
    p.step(RGB, 0.0)
    assert p.mode != "walk to tree"


def test_not_loaded_land_is_rejected_and_good_pictures_kept():
    lab = {"kinds": "1" * (32 * 18), "dists": [10.0] * (32 * 18)}
    sky = np.zeros((360, 640, 3), np.uint8) + np.array([110, 160, 210], np.uint8)
    assert rec.not_loaded(sky, lab) > 0.9
    ground = np.random.default_rng(0).integers(40, 120, (360, 640, 3)).astype(np.uint8)
    assert rec.not_loaded(ground, lab) == 0.0


def test_the_player_only_gets_the_picture():
    src = (HERE / "player.py").read_text(encoding="utf-8")
    assert "cmd(" not in src and "state.jsonl" not in src and "aiwood" not in src
    # scoring and labels live in play.py / record.py, never in the player
    assert re.search(
        r"r = pl\.step\(im, t\)", (HERE / "play.py").read_text(encoding="utf-8")
    )


def test_the_task_doc_and_the_code_agree():
    doc = (ROOT / "docs" / "luanti-wood-task.md").read_text(encoding="utf-8")
    src = (HERE / "play.py").read_text(encoding="utf-8")
    assert "after 120 seconds" in doc and "SECONDS, TOD, HZ = 120.0" in src
    assert "at least 4 logs" in doc and '"success": end["logs"] >= 4' in src
    assert "at least 15 of 20" in doc and "at least 8 worlds more" in doc
