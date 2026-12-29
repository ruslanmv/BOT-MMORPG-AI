"""The watched hunt for weak enemies (devtools/outdoor_map/night/hunt_small.py), without a game."""

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "night")
)
from hunt_small import Hunt  # noqa: E402


class World:
    """One enemy in front with ``lives`` hits; ``script`` can change what is seen at a time."""

    def __init__(self, levels=(5,), lives=6, hurts=0.0, script=None):
        self.t, self.hp, self.lives, self.levels = 0.0, 1.0, lives, list(levels)
        self.hurts, self.script, self.sent = hurts, script or (lambda w: {}), []

    def look(self):
        self.t += 0.1
        n = len(self.levels) if self.lives > 0 else 0
        bars = [
            (0.45 + 0.1 * i, 0.3, 0.45 + 0.1 * i + 0.005 * self.lives, 0.31)
            for i in range(n)
        ]
        s = {"hp": self.hp, "bars": bars} | self.script(self)
        return "picture", s["hp"], s["bars"]

    def read(self, full, bar):
        return self.levels[round((bar[0] - 0.45) / 0.1)]

    def send(self, action, **args):
        self.sent.append((self.t, action, args))
        self.t += args.get("seconds", 0.05)
        if action == "click":
            self.lives -= 1
            self.hp = max(0.0, self.hp - self.hurts)
        return {"ok": True}

    def sleep(self, s):
        self.t += s

    def hunt(self, **kw):
        h = Hunt(self.look, self.read, self.send, 20, lambda: self.t, self.sleep, **kw)
        rows = []
        return h.run(2, rows.append), rows

    def clicks(self):
        return [t for t, a, _ in self.sent if a == "click"]


def test_weak_enemy_is_beaten():
    seen, rows = World().hunt()
    assert [r["end"] for r in rows] == ["won"] and seen["fights"] == 1
    assert rows[0]["health_after"] == 1.0


def test_no_click_when_too_strong_unread_or_many():
    for levels in ((25,), (None,), (5, None), (5, 40), (5, 5, 5)):
        w = World(levels)
        seen, rows = w.hunt()
        assert not rows and not w.clicks(), levels
        assert "nobody weak enough" in seen["stopped"]


def test_two_different_readings_are_no_reading():
    w, n = World(), []
    w.read = lambda full, bar: n.append(1) or (8 if len(n) % 2 else 82)
    assert not w.hunt()[1] and not w.clicks()


def test_nothing_is_pressed_on_a_screen_without_health():
    """A menu opens at second 4 with no bar in sight: no click, and it is not called won."""
    w = World(lives=99, script=lambda w: {"hp": None, "bars": []} if w.t > 4 else {})
    seen, rows = w.hunt()
    assert rows[0]["end"] == "left: health unreadable"
    assert max(t for t, *_ in w.sent) <= 4.2 and "health unreadable" in seen["stopped"]


def test_leaves_below_half_health():
    w = World(lives=99, hurts=0.1)
    _, rows = w.hunt()
    assert rows[0]["end"] == "left: health below half" and rows[0]["lowest"] >= 0.3
    assert any(a == "hold" and "s" in k["keys"] for _, a, k in w.sent)


def test_never_walks_on_and_steps_are_limited():
    w = World(lives=0)
    w.hunt()
    assert not [1 for _, a, _ in w.sent if a == "hold"]
    w = World(lives=99)
    _, rows = w.hunt()
    first = rows[0]["seconds"]
    steps = [t for t, a, k in w.sent if a == "hold" and k["keys"] == ["w"]]
    assert first <= 66 and len(steps) <= 12 * len(rows)  # 60 s and the way out
    assert len(rows) == 2  # two fights without a win: it stops


def test_a_bar_hidden_for_one_look_is_not_won():
    w = World(lives=8, script=lambda w: {"bars": []} if 3.0 < w.t < 3.4 else {})
    _, rows = w.hunt()
    assert rows[0]["end"] == "won" and rows[0]["clicks"] == 8
