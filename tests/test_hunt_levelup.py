import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "night")
)
import hunt_levelup as h  # noqa: E402


def test_the_red_mark_closest_to_straight_ahead_comes_first():
    marks = [(-120.0, 0.1, 0.6), (-35.0, 0.3, 0.5), (90.0, 0.9, 0.5)]
    assert h.first_mark(marks)[0] == -35.0
    assert h.first_mark([]) is None


def test_only_kinds_whose_check_passed_are_pressed(monkeypatch):
    sent = []
    monkeypatch.setattr(h, "shot", lambda tmp: "picture")
    monkeypatch.setattr(h.detect, "f_prompt", lambda full: (1, 2, 3, 4))
    monkeypatch.setattr(h.detect, "prompt_crop", lambda full, p: "row")
    kinds = iter(["item", "item", "talk"])
    monkeypatch.setattr(h.detect, "prompt_kind", lambda row, k: next(kinds))
    monkeypatch.setattr(h.host, "send", lambda *a, **k: sent.append((a, k)))
    monkeypatch.setattr(h.time, "sleep", lambda s: None)
    seen = {"not_pressed": 0}
    assert h.press_panels("t", {}, {"item", "chest"}, seen) == 2
    assert seen == {"not_pressed": 1, "picked_item": 2} and len(sent) == 2


def test_a_strong_enemy_beside_a_weak_one_forbids_the_fight():
    near, far = (0.4, 0.3, 0.5, 0.31), (0.7, 0.3, 0.74, 0.31)
    assert h.choose([(near, 4), (far, 60)], 35) == (None, None)
    assert h.choose([(far, 4), (near, 6)], 35) == (
        (near, 6),
        None,
    )  # the nearer one first
    assert h.choose([(near, None), (far, 4)], 35) == (
        None,
        near,
    )  # read it before anything else
    assert h.choose([(near, 4), (far, None)], 35) == ((near, 4), None)
    assert h.choose([], 35) == (None, None)


def test_two_pictures_must_say_the_same_level():
    a, b = (0.4, 0.3, 0.5, 0.31), (0.7, 0.3, 0.74, 0.31)
    assert h.same_again([(a, 8)], [((0.41, 0.3, 0.5, 0.31), 8)])
    assert not h.same_again([(a, 8)], [(a, 82)])
    assert not h.same_again([(a, 8)], [(a, 8), (b, 8)])


def test_nothing_is_pressed_on_a_screen_without_her_health_bar(monkeypatch):
    sent, health = [], [None]
    monkeypatch.setattr(h, "CAL", "calibration")
    monkeypatch.setattr(h, "TMP", Path("no-such-picture.png"))
    monkeypatch.setattr(h, "_bar", {"at": -1e9, "health": None})
    monkeypatch.setattr(h.cv2, "imread", lambda p: "picture")
    monkeypatch.setattr(h.e, "health", lambda full, cal: health[0])

    def send(what, **k):
        if what != "screenshot":
            sent.append((what, k.get("name")))
        return {"ok": what != "refused"}

    monkeypatch.setattr(h.host, "send", send)
    h.act("click", x=1, y=1)
    h.act("key", name="e")
    h.act("key", name="4")  # the revival window
    assert not sent
    h.act("key", name="x")  # letting go of a wall is always allowed
    health[0] = 0.8
    h._bar["at"] = -1e9
    h.act("key", name="e")
    assert sent == [("key", "x"), ("key", "e")]
    with pytest.raises(RuntimeError):
        h.act("refused")


class Fight:
    """One enemy; ``see(t)`` gives (health, bars) for a picture at that time."""

    def __init__(self, monkeypatch, tmp_path, see):
        self.t, self.sent, self.log = 0.0, [], tmp_path / "fights.jsonl"
        self.now = (1.0, [])

        def shot(tmp):
            self.t += 0.1
            self.now = see(self.t, len(self.sent))
            return np.zeros((720, 1280, 3), np.uint8)

        clock = types.SimpleNamespace(time=lambda: self.t, sleep=lambda s: setattr(self, "t", self.t + s))  # fmt: skip
        monkeypatch.setattr(h, "time", clock)
        monkeypatch.setattr(h, "ROOT", tmp_path)
        monkeypatch.setattr(h, "shot", shot)
        monkeypatch.setattr(h, "act", lambda a, **k: self.sent.append(a) if a == "click" else None)  # fmt: skip
        monkeypatch.setattr(h, "frozen", lambda full: False)
        monkeypatch.setattr(h.e, "health", lambda full, cal: self.now[0])
        monkeypatch.setattr(h.healthbar, "find", lambda full: self.now[1])

    def run(self):
        return h.fight("t", "cal", (0.45, 0.5, 0.55, 0.51), 4, 1, self.log)


def bar(share=1.0):
    return [(0.5 - 0.05 * share, 0.5, 0.5 + 0.05 * share, 0.51)]


def test_a_fight_ends_when_health_cannot_be_read(monkeypatch, tmp_path):
    f = Fight(monkeypatch, tmp_path, lambda t, n: (None, []) if t > 3 else (1.0, bar()))
    assert f.run()["end"] == "left: health cannot be read" and f.t < 12


def test_a_bar_gone_for_one_look_is_not_won_and_a_hit_is_noted(monkeypatch, tmp_path):
    f = Fight(monkeypatch, tmp_path, lambda t, n: (1.0, [] if 3 < t < 3.2 or n >= 20 else bar(1 - n / 25)))  # fmt: skip
    row = f.run()
    assert row["end"] == "won" and row["hit_seen"] and len(f.sent) >= 20
    f = Fight(monkeypatch, tmp_path, lambda t, n: (1.0, bar() if n < 4 else []))
    row = f.run()
    assert row["end"] == "won" and not row["hit_seen"]  # perhaps only out of sight


def test_a_fight_never_takes_longer_than_a_minute(monkeypatch, tmp_path):
    f = Fight(monkeypatch, tmp_path, lambda t, n: (1.0, bar(1 - 0.0025 * n)))
    row = f.run()
    assert row["end"].startswith("left") and row["seconds"] < 70


def test_a_flower_on_the_way_is_not_a_chest(monkeypatch):
    picked, seen = iter(["item", None, "chest"]), {"chests": 0, "not_pressed": 0}

    def press(tmp, kinds, allowed, s, *a):
        k = next(picked)
        if k:
            s["picked_" + k] = s.get("picked_" + k, 0) + 1
        return bool(k)

    monkeypatch.setattr(h, "press_panels", press)
    monkeypatch.setattr(h, "shot", lambda tmp: np.zeros((720, 1280, 3), np.uint8))
    monkeypatch.setattr(h.e, "health", lambda full, cal: 1.0)
    monkeypatch.setattr(h.cm, "find", lambda *a, **k: (640, 200))
    monkeypatch.setattr(h, "chest_metres", lambda *a: None)
    monkeypatch.setattr(h, "chest_arrow", lambda *a: None)
    monkeypatch.setattr(h, "act", lambda *a, **k: None)
    monkeypatch.setattr(h.time, "sleep", lambda s: None)
    assert h.to_chest("t", "cal", "icon", {}, {"item", "chest"}, seen)
    assert seen["chests"] == 1 and seen["picked_item"] == 1


def test_three_walls_in_a_minute_end_the_hunt():
    w = h.Walls()
    assert [w.off(t, 0.48) for t in (0, 11, 22)] == [False, False, True]
    w = h.Walls()
    assert not any(w.off(t, 0.3) for t in (0, 40, 80, 120))
    assert w.scores == [0.3] * 4


def test_the_whole_hunt_ends_at_walls(monkeypatch, tmp_path, capsys):
    """The real main loop, with a screen that never looks like walking: it must end by itself after three walls."""
    now = [0.0]
    monkeypatch.setattr(
        h, "time",
        types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)),
    )  # fmt: skip
    screen = np.random.default_rng(1).integers(0, 255, (1080, 1920, 3), np.uint8)
    monkeypatch.setattr(h, "shot", lambda tmp: screen)
    monkeypatch.setattr(h, "act", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(h, "turn", lambda *a, **k: None)
    monkeypatch.setattr(h, "unfreeze", lambda *a: False)
    monkeypatch.setattr(h.e, "health", lambda full, cal: 1.0)
    monkeypatch.setattr(h.calibrate.Calibration, "load", staticmethod(lambda p: "cal"))
    hud = types.SimpleNamespace(score=lambda im: 0.48, learn=lambda im: None)
    monkeypatch.setattr(h.e, "Hud", type("Hud", (), {"__new__": lambda c, *a: hud, "corner": staticmethod(lambda f: f)}))  # fmt: skip
    h.main(["--minutes", "4", "--out", str(tmp_path)])
    said = h.json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["climbs_left"] == 3 and said["ended"].startswith("three times")
    assert said["wall_scores"] == [0.48] * 3 and now[0] < 60


def test_a_chest_behind_a_wall_is_left_after_two_walls(monkeypatch, tmp_path, capsys):
    """The marker stays in sight all the time and every run towards it ends on the wall (2026-12-28: 21 times in one hunt)."""
    now, wall, sent = [0.0], [False], []
    clock = types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))  # fmt: skip
    monkeypatch.setattr(h, "time", clock)
    screen = np.random.default_rng(1).integers(0, 255, (1080, 1920, 3), np.uint8)
    monkeypatch.setattr(h, "shot", lambda tmp: screen)

    def act(what, **k):
        now[0] += k.get("seconds", 0.1)
        sent.append(k.get("why", ""))
        if "run to the chest" in k.get("why", ""):
            wall[0] = True
        if k.get("name") == "x":
            wall[0] = False

    monkeypatch.setattr(h, "act", act)
    monkeypatch.setattr(h, "turn", lambda *a, **k: None)
    monkeypatch.setattr(h, "unfreeze", lambda *a: False)
    monkeypatch.setattr(h, "press_panels", lambda *a, **k: 0)
    monkeypatch.setattr(h, "chest_metres", lambda *a: None)
    monkeypatch.setattr(h, "chest_arrow", lambda *a: None)
    monkeypatch.setattr(h.pr, "checked", lambda *a: {"item", "chest"})
    monkeypatch.setattr(h.cm, "load", lambda p: "icon")
    monkeypatch.setattr(h.cm, "find", lambda *a, **k: (640, 200))
    monkeypatch.setattr(h.healthbar, "find", lambda full: [])
    monkeypatch.setattr(h.mobs, "find", lambda full: [])
    monkeypatch.setattr(h.e, "health", lambda full, cal: 1.0)
    monkeypatch.setattr(h.calibrate.Calibration, "load", staticmethod(lambda p: "cal"))
    hud = types.SimpleNamespace(score=lambda im: 0.48 if wall[0] else 1.0, learn=lambda im: None)  # fmt: skip
    monkeypatch.setattr(h.e, "Hud", type("Hud", (), {"__new__": lambda c, *a: hud, "corner": staticmethod(lambda f: f)}))  # fmt: skip
    h.main(["--minutes", "4", "--out", str(tmp_path)])
    said = h.json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["chest_walls"] == said["climbs_left"] == 2
    assert sum("round the wall to the chest" in w for w in sent) == 1
    assert said["ended"].startswith("nothing near") and now[0] < 60
