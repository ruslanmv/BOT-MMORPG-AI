"""Teleport through the big map: picking a waypoint, the area memory, and the checked steps (pretend game)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map")
)
import teleport as t  # noqa: E402


def test_unlocked_pins_are_blue_and_locked_ones_grey():
    blue = np.zeros((28, 23, 3), np.uint8)
    blue[10:18, 8:15] = (230, 170, 40)  # BGR blue diamond
    grey = np.full((28, 23, 3), 120, np.uint8)
    assert t.unlocked(blue)
    assert not t.unlocked(grey)


def test_pick_lands_far_from_explored_places_and_stays_on_screen():
    pts = [(700.0, 360.0), (900.0, 600.0), (300.0, 600.0), (1100.0, 400.0)]
    # (700,360) is too close; (1100,400) lies under the panel; the west one is further from an earlier area in the east
    (x, y), land = t.pick(pts, [0.0, 0.0], [[0.0, 0.0], [300.0, 250.0]])
    assert (x, y) == (300.0, 600.0)
    assert np.allclose(land, [-340.0, 240.0])
    assert t.pick([(700.0, 360.0)], [0.0, 0.0], [[0.0, 0.0]]) is None


def test_areas_keep_their_own_memory(tmp_path):
    a = t.Areas(tmp_path / "area.json")
    assert a.memory(tmp_path / "main") == str(tmp_path / "main")
    a.moved([-340.0, 240.0])
    b = t.Areas(tmp_path / "area.json")
    assert b.area == 1 and b.memory(tmp_path / "main").endswith("main-area1")
    assert b.places[-1] == [-340.0, 240.0]


class _Game:
    """Pretend game: answers the steps, and shows what the checks expect."""

    def __init__(self, panel=True, comes_back=True):
        self.sent, self.state, self.panel, self.comes_back = (
            [],
            "walk",
            panel,
            comes_back,
        )

    def send(self, action, **k):
        self.sent.append((action, k.get("name") or (k.get("x"), k.get("y"))))
        if action == "key" and k.get("name") == "m":
            self.state = "map"
        elif action == "click" and self.state == "map" and self.panel:
            self.state = "panel"
        elif action == "key" and k.get("name") == "f" and self.state == "panel":
            self.state = "walk" if self.comes_back else "loading"
        elif action == "key" and k.get("name") == "escape":
            self.state = "walk"
        return {"ok": True}

    def shot(self):
        return self.state


def _patch(monkeypatch):
    monkeypatch.setattr(t, "map_open", lambda img, icons: img in ("map", "panel"))
    monkeypatch.setattr(t, "panel_open", lambda img, icons: img == "panel")
    monkeypatch.setattr(t, "find_waypoints", lambda img, icons: [(300.0, 600.0)])


def test_go_teleports_and_starts_a_new_area(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(), t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, {}, areas, lambda img: img == "walk", lambda s: None)
    assert r["ok"], r
    assert [s[0] for s in g.sent] == ["key", "click", "key"]
    assert areas.area == 1


def test_go_closes_the_map_when_the_panel_is_not_a_waypoint(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(panel=False), t.Areas(tmp_path / "area.json")
    r = t.go(g.send, g.shot, {}, areas, lambda img: img == "walk", lambda s: None)
    assert not r["ok"] and "panel" in r["why"]
    assert g.sent[-1] == ("key", "escape") and areas.area == 0
    assert ("key", "f") not in g.sent  # never pressed F on something else


def test_go_reports_when_the_game_does_not_come_back(tmp_path, monkeypatch):
    _patch(monkeypatch)
    g, areas = _Game(comes_back=False), t.Areas(tmp_path / "area.json")
    r = t.go(
        g.send, g.shot, {}, areas, lambda img: img == "walk", lambda s: None, wait_s=3
    )
    assert not r["ok"] and areas.area == 0
