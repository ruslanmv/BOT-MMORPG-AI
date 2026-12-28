import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "night")
)
import hunt_small as h  # noqa: E402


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
