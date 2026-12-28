"""The checked jump to a Statue of the Seven (devtools/outdoor_map/statue.py), with a pretend game. No real picture, no key."""

import ast
import json
import sys
import types
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "outdoor_map"))
import statue as st  # noqa: E402
import teleport as tp  # noqa: E402

RNG = np.random.default_rng(5)
ICON = cv2.resize(RNG.integers(0, 255, (9, 7, 3), np.uint8), (30, 38))
CLOSE = cv2.resize(RNG.integers(0, 255, (8, 8, 3), np.uint8), (32, 32))
ICONS = {"map_close": CLOSE}
LAND = cv2.GaussianBlur(RNG.integers(60, 120, (720, 1280, 3), np.uint8), (0, 0), 6)


def big_map(*middles, close=True):
    im = LAND.copy()
    for x, y in middles:
        im[y - 19 : y + 19, x - 15 : x + 15] = ICON
    if close:
        im[20:52, 1200:1232] = CLOSE
    return im


class Game:
    """The map with statues at ``at``; ``names``: what each panel says. The last four values say what goes wrong."""

    def __init__(self, at, names=None, after="walk", panel=True, load=3, refuse=None):
        self.at, self.names = at, names or [True] * len(at)
        self.after, self.panel, self.load, self.refuse = after, panel, load, refuse
        self.state, self.sent, self.which, self.view = "walk", [], None, 1

    def send(self, what, **k):
        name = k.get("name") or what
        self.sent.append((name, k.get("x"), k.get("y")))
        if name == self.refuse:
            return {"ok": False}
        if name == "m":
            self.state = "map"
        elif what == "click" and self.panel:
            self.which = min(range(len(self.at)), key=lambda i: abs(self.at[i][0] - k["x"]) + abs(self.at[i][1] - k["y"]))  # fmt: skip
            self.state = "panel"
        elif name == "f" and self.state == "panel":
            self.state = "loading" if self.after == "walk" else self.after
        elif name == "escape":
            self.state = {"panel": "map", "map": "walk"}.get(self.state, "menu")
        return {"ok": True}

    def shot(self):
        if self.state == "loading":
            self.load -= 1
            if self.load <= 0:
                self.state, self.view = "walk", self.view + 1
        if self.state == "map":
            return big_map(*self.at)
        if self.state == "panel":
            im = big_map(*self.at, close=False)
            im[:, 840:] = 20 + self.which
            return im
        return np.full((720, 1280, 3), {"walk": 200, "menu": 90}.get(self.state, 0), np.uint8)  # fmt: skip


def go(g, tmp_path, **kw):
    slept, areas = [], kw.pop("areas", None) or tp.Areas(tmp_path / "area.json")
    r = st.jump(
        g.send, g.shot, ICONS, ICON, areas,
        walking=lambda im: im.mean() == 200,
        sleep=slept.append,
        safe=kw.pop("safe", lambda im: g.names[int(im[0, 900, 0]) - 20] if im[0, 900, 0] < 40 else True),
        **kw,
    )  # fmt: skip
    assert r["code"] in st.CODES and g.state != "menu"
    return r, areas, sum(slept)


def pressed(g, name="f"):
    return sum(s[0] == name for s in g.sent)


def test_the_middle_comes_from_the_icon_and_one_statue_is_one_spot():
    s = st.find(big_map((500, 300), (700, 420)), ICON)
    assert sorted((round(a["x"]), round(a["y"])) for a in s) == [(500, 300), (700, 420)]
    assert st.find(np.zeros((720, 1280, 3), np.uint8), ICON) == []  # a flat picture
    assert st.find(big_map((500, 300)), None) == []


def test_right_of_940_is_seen_but_only_watched_until_reviewed():
    im = big_map((939, 300), (940, 420), (1180, 200), (1240, 300), (400, 690))
    why = {round(s["x"]): s["why_not"] for s in st.find(im, ICON)}
    assert why == {939: "", 940: "only_watched", 1180: "only_watched", 1240: "at_the_edge", 400: "at_the_edge"}  # fmt: skip
    why = {round(s["x"]): s["why_not"] for s in st.find(im, ICON, wide=True)}
    assert why[1180] == why[940] == "" and why[1240] == "at_the_edge"


def test_a_jump_is_noted_only_after_she_was_seen_there_twice(tmp_path):
    g = Game([(500, 300)])
    r, areas, _ = go(g, tmp_path)
    assert r["ok"] and r["walking"] and r["moved"] and areas.area == 1
    assert areas.world == [-140.0, -60.0] and pressed(g) == 1

    class Flash(Game):  # one bright look while it loads
        def shot(self):
            if self.state == "loading" and self.load == 6:
                self.load -= 1
                return np.full((720, 1280, 3), 200, np.uint8)
            return super().shot()

    g = Flash([(500, 300)], load=6)
    r, areas, _ = go(g, tmp_path)
    assert r["ok"] and g.state == "walk"  # not already at the flash


@pytest.mark.parametrize(
    "game, code, walks",
    [
        (dict(at=[]), "no_statue_seen", True),
        (dict(at=[(1000, 300)]), "only_unreviewed", True),
        (dict(at=[(500, 300)], names=[False]), "place_not_quiet", True),
        (dict(at=[(500, 300)], names=["near"]), "place_not_quiet", True),
        (dict(at=[(500, 300)], panel=False), "no_panel", True),
        (dict(at=[(500, 300)], after="panel"), "not_taken", True),
        (dict(at=[(500, 300)], after="map"), "not_taken", True),
        (dict(at=[(500, 300)], load=10**6), "no_walking_screen", False),
        (dict(at=[(500, 300)], refuse="click"), "helper_refused", True),
        (dict(at=[(500, 300)], refuse="f"), "helper_refused", None),
        (dict(at=[(500, 300)], refuse="m"), "helper_refused", True),
    ],
)
def test_every_failure_has_its_reason_and_changes_no_memory(tmp_path, game, code, walks):  # fmt: skip
    g = Game(**game)
    r, areas, _ = go(g, tmp_path)
    assert (r["ok"], r["code"]) == (False, code) and areas.area == 0
    assert walks is None or r["walking"] is walks
    if code in ("no_statue_seen", "only_unreviewed", "place_not_quiet", "no_panel"):
        assert not pressed(g) and g.state == "walk"
    if code == "only_unreviewed":
        assert [s[:2] for s in r["only_watched"]] == [[1000, 300]]
        assert not pressed(g, "click")


def test_a_name_on_the_map_itself_is_no_panel(tmp_path):
    g = Game([(500, 300)], panel=False)
    assert go(g, tmp_path, safe=lambda im: True)[0]["code"] == "no_panel"
    assert not pressed(g)


def test_the_second_statue_is_tried_and_the_refused_picture_is_kept(tmp_path):
    g, kept = Game([(600, 340), (400, 200)], names=[False, True]), []
    r, areas, _ = go(g, tmp_path, keep=lambda im, *a: kept.append(a))
    assert r["ok"] and r["pin"] == [400, 200] and kept == [(600, 340, "place_not_quiet")]  # fmt: skip


def test_a_new_place_is_far_and_not_a_used_up_one(tmp_path):
    areas = tp.Areas(tmp_path / "area.json")
    areas.moved([-240.0, -160.0])  # the statue at (400, 200), used up
    areas.used_up()
    areas.moved([0.0, 0.0])
    g = Game([(400, 200), (600, 340), (800, 500)])
    r, areas, _ = go(g, tmp_path, far=True, areas=areas)
    assert r["ok"] and r["pin"] == [800, 500]
    areas = tp.Areas(tmp_path / "other.json")
    r, _, _ = go(Game([(600, 340)]), tmp_path, far=True, areas=areas)
    assert r["code"] == "no_other_place"  # the one beside her
    assert go(Game([(600, 340)]), tmp_path, areas=areas)[0]["ok"]  # good for healing


def test_a_jump_that_leads_nowhere_is_noticed(tmp_path):
    ground = cv2.GaussianBlur(RNG.integers(0, 255, (4, 192, 192), np.uint8)[0], (0, 0), 3)  # fmt: skip
    other = cv2.GaussianBlur(RNG.integers(0, 255, (192, 192), np.uint8), (0, 0), 3)
    assert st.same_view(ground, ground) and not st.same_view(ground, other)
    assert not st.same_view(ground, None)
    r, areas, _ = go(Game([(300, 300)]), tmp_path, far=True, view=lambda im: ground)
    assert (r["ok"], r["code"], r["walking"], areas.area) == (False, "same_place", True, 0)  # fmt: skip
    r, areas, _ = go(Game([(300, 300)]), tmp_path, view=lambda im: ground)
    assert r["ok"] and not r["moved"] and areas.area == 0  # healing at the same statue
    g = Game([(300, 300)])
    r, areas, _ = go(g, tmp_path, far=True, view=lambda im: other if g.view > 1 else ground)  # fmt: skip
    assert r["ok"] and areas.area == 1


def test_no_new_place_is_said_with_every_reason_and_unsure_stops_at_once():
    no = {"ok": False, "why": "nothing", "walking": True}
    r = st.new_place([("a", lambda: no), ("b", lambda: no)])
    assert not r["ok"] and r["walking"] and r["why"] == "a: nothing; b: nothing"
    r = st.new_place([("a", lambda: no), ("b", lambda: {"ok": True, "why": "x", "walking": True})])  # fmt: skip
    assert r["ok"] and r["by"] == "b"
    for lost in ({"ok": True, "why": "?"}, {"ok": True, "walking": False}, None):
        r = st.new_place([("a", lambda: lost), ("b", lambda: pytest.fail("no more"))])
        assert not r["ok"] and not r["walking"]


def test_walking_needs_the_map_gone_and_a_sign_of_her(monkeypatch):
    hud = types.SimpleNamespace(score=lambda im: 0.9)
    walk, m = np.full((720, 1280, 3), 200, np.uint8), big_map()
    for h, health, want in ((hud, None, True), (None, 0.8, True), (None, None, False)):
        w = st.walking_screen(ICONS, h, lambda im: health)
        assert w(walk) is want and w(m) is False and w(None) is False


def test_the_look_before_the_map_counts_as_back_again():
    class Hud:
        def __init__(self, c):
            self.refs = [c]

        corner = staticmethod(lambda im: im[:20, :20, 0])

    base, now = Hud(np.eye(20) * 90), cv2.resize(ICON, (40, 40))
    h = st.hud_now(Hud, now, base)
    assert len(h.refs) == 2 and np.array_equal(h.refs[0], now[:20, :20, 0])
    assert st.hud_now(Hud, np.zeros((40, 40, 3), np.uint8), base) is base
    assert st.hud_now(Hud, None) is None


@pytest.mark.parametrize("loop", ["night_loop", "levelup_loop", "way_eyes_pairs_loop"])
def test_the_loops_use_the_checked_way(loop):
    """They run on the PC only, so their text is checked: no own statue search, no area noted by hand, the map is never moved."""
    text = (ROOT / "devtools/outdoor_map/night" / f"{loop}.py").read_text(encoding="utf-8")  # fmt: skip
    tree = ast.parse(text)
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]  # fmt: skip
    assert "matchTemplate" not in calls and "moved" not in calls
    assert not {"move_map", "wide"} & {k.arg for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords}  # fmt: skip
    if loop == "levelup_loop":
        new = next(n for n in tree.body if isinstance(n, ast.If) and "new_place" in ast.unparse(n.test))  # fmt: skip
        stop = [n for n in new.body if isinstance(n, ast.If) and "_r['ok']" in ast.unparse(n.test)]  # fmt: skip
        assert len(stop) == 1 and "SystemExit" in ast.unparse(stop[0])


def test_the_offline_check_reads_pictures_and_writes_nothing(tmp_path, capsys):
    cv2.imwrite(str(tmp_path / "icon.png"), ICON)
    cv2.imwrite(str(tmp_path / "map.png"), big_map((500, 300), (1100, 300)))
    assert st.main(["--icon", str(tmp_path / "icon.png"), str(tmp_path / "map.png")]) == 0  # fmt: skip
    d = json.loads(capsys.readouterr().out)
    assert (d["statues"], d["left_of_940"]) == (2, 1)
    assert st.main(["--icon", str(tmp_path / "icon.png"), str(tmp_path / "no.png")]) == 1  # fmt: skip
