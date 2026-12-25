"""Luanti wood player (devtools/luanti_wood): geometry, the hand-written rule, and what the player may know."""

import importlib
import re
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "devtools" / "luanti_wood"
NAMES = ("game", "record", "player", "eyes", "film", "play")


def load():
    """Our modules have short names that other dev tools use too (play, game): load them, then give the names back."""
    before = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        return [importlib.import_module(n) for n in ("player", "record", "play")]
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(before)


pl, rec, play = load()


class FakeGame:
    """Records what the player presses; it has no cmd(): the player must never need the development mod."""

    def __init__(self):
        self.down, self.moves = set(), []

    def key_down(self, k):
        self.down.add(k)

    def key_up(self, k):
        self.down.discard(k)

    def tap(self, k):
        self.moves.append(("tap", k))

    def button(self, n, press):
        self.down.add("punch") if press else self.down.discard("punch")

    def mouse(self, dx, dy):
        self.moves.append((dx, dy))


def view(kind_at=None, dist=30.0):
    """A synthetic answer of the eyes: everything solid ground/sky, plus (rows, cols, distance) patches of trunk."""
    P = np.full((5, pl.ROWS, pl.COLS), 0.01)
    P[pl.SOLID, 9:], P[pl.SKY, :9] = 0.95, 0.95
    D = np.full((pl.ROWS, pl.COLS), dist)
    down = -np.sin(np.radians(pl.cell_angles(5)[1]))  # flat ground, 1.6 below the eyes
    D[10:] = np.minimum(dist, 1.6 / np.maximum(down[10:], 0.01))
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


def turned(p, yaw=None, pitch=None):
    """The hand has finished its turn (or stands at the given angles)."""
    p.hand.yaw = p.hand.want[0] if yaw is None else yaw
    p.hand.pitch = p.hand.want[1] if pitch is None else pitch
    p.hand.past = [(0.0, p.hand.yaw, p.hand.pitch)]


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
    turned(p)
    eyes["now"] = view([(slice(4, 13), slice(15, 17), 8.0)])
    p.step(RGB, 0.1)
    assert "w" in g.down and "punch" not in g.down
    eyes["now"] = view([(slice(0, 16), slice(12, 20), 1.9)])
    p.step(RGB, 0.2)
    turned(p)
    p.step(RGB, 0.3)
    assert p.mode == "punch" and g.down == {"punch"}


def with_log(rgb):
    """The same picture with a log in the first pocket slot."""
    out = rgb.copy()
    out[334:352, 211:226] = (200, 160, 110)
    return out


def test_keeps_punching_through_a_blink_until_the_log_is_in_the_pocket():
    g, p, eyes = make()
    near = view([(slice(0, 16), slice(12, 20), 1.9)])
    eyes["now"] = near
    t = 0.0
    while t < 1.0:
        p.step(RGB, t)
        turned(p)
        t += 0.1
    assert "punch" in g.down and p.got == 0
    eyes["now"] = view()  # one blink of the model must not restart the 3.5-second punch
    p.step(RGB, t)
    assert "punch" in g.down
    eyes["now"] = near
    while t < 3.4:
        t += 0.1
        p.step(RGB, t)
        assert "punch" in g.down
    for _ in range(3):
        t += 0.1
        p.step(with_log(RGB), t)
    assert p.got == 1


def test_a_log_that_never_comes_out_is_given_up():
    _g, p, eyes = make()
    eyes["now"] = view([(slice(8, 11), slice(15, 17), 3.4)])
    p.go("punch", 0.0)
    t = 0.0
    while t < 14 and not p.bad:
        p.step(RGB, t)
        turned(p)
        t += 0.1
    assert (
        p.got == 0 and 4 < t < 7
    )  # tried twice, once from closer, and nothing cracked
    assert p.log_to_punch(p.read(RGB), t) is None  # not this one again


def test_the_pocket_only_counts_new_things():
    pocket, noise = pl.Pocket(), np.random.default_rng(0)
    base = noise.integers(20, 90, (360, 640, 3)).astype(np.uint8)
    pocket.remember(base)
    assert not pocket.arrived(base) and not pocket.arrived(base)
    assert not pocket.arrived(with_log(base)) and pocket.arrived(with_log(base))
    big = np.repeat(np.repeat(base, 3, 0), 3, 1)  # the same at 1920x1080
    pocket.remember(big)
    big2 = np.repeat(np.repeat(with_log(base), 3, 0), 3, 1)
    assert not pocket.new(big) and pocket.new(big2)
    # the bar is see-through: cracks and wood chips behind it are not new things
    behind = base.copy()
    behind[330:360, 205:330] //= 3
    chip = base.copy()
    chip[340:348, 215:223] = (110, 95, 80)
    pocket.remember(base)
    assert not pocket.new(behind) and not pocket.new(chip)
    two = with_log(base)
    pocket.remember(two)
    two = two.copy()
    two[346:354, 225:230:2] = 235  # the number 2 appears
    assert pocket.new(two)


def test_stone_does_not_crack_and_wood_does():
    def punch(cracking):
        c, r = pl.Cracks(), None
        for i in range(17):
            im = RGB.copy()
            if cracking and i > 9:
                im[165:200, 270:310:4] = 10
            r = c.step(im, i / 10)
            assert r is None or i >= 15
        return r

    assert punch(True) is True and punch(False) is False


def test_walks_away_from_a_place_that_gives_no_wood():
    _g, p, eyes = make()
    eyes["now"] = view([(slice(0, 16), slice(0, 32), 1.5)])  # a cliff taken for bark
    t, modes = 0.0, []
    while t < 20:
        p.step(RGB, t)
        turned(p)
        modes.append(p.mode)
        t += 0.1
    assert "explore" in modes and modes.index("explore") < 150


def test_looks_all_around_when_it_sees_no_tree_then_walks_on():
    _g, p, eyes = make()
    eyes["now"] = view()
    seen = set()
    for i in range(40):
        p.step(RGB, i / 10)
        seen.add(round(p.hand.want[0]))
        turned(p)
        if p.mode == "explore":
            break
    assert p.mode == "explore" and max(seen) >= 315


def test_logs_out_of_reach_are_not_targets():
    _g, p, eyes = make()
    P, D = view(
        [(slice(0, 3), slice(15, 17), 9.0)]
    )  # a trunk piece high up, only 9 blocks away
    turned(p, 0.0, -20.0)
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


def test_the_verdict_follows_the_written_rule():
    def runs(wins):
        return [{"seed": 7001 + i, "logs": 4 if i < wins else 3} for i in range(20)]

    def v(ai, punch, rnd):
        return play.verdict(runs(ai), runs(punch), runs(rnd))["verdict"]

    assert v(15, 7, 0) == "PASS" and v(20, 12, 3) == "PASS"
    assert v(14, 0, 0) == "FAIL"  # not often enough
    assert v(19, 12, 0) == "FAIL"  # not enough better than walking and punching
    with pytest.raises(ValueError):
        play.verdict(runs(15)[:19], runs(0)[:19], runs(0)[:19])


def test_never_digs_below_its_own_feet():
    g, p, eyes = make()
    look = view([(slice(8, 14), slice(14, 18), 3.0)])
    s = {"P": look[0], "D": look[1], "pitch": 60.0, "yaw": 0.0}
    s["az"], s["el"] = pl.cell_angles(60.0)
    s["up"] = s["D"] * np.sin(np.radians(s["el"]))
    assert p.log_to_punch(s, 0.0) is None  # "wood" 2.6 blocks down: a hole, not a tree
    s["pitch"] = 5.0
    s["az"], s["el"] = pl.cell_angles(5.0)
    s["up"] = s["D"] * np.sin(np.radians(s["el"]))
    assert p.log_to_punch(s, 0.0) is not None
