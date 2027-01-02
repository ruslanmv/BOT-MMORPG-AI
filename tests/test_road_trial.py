"""No keyboard input. Synthetic tests for the timed line-following mode."""

import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
import numpy as np

pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map"))
import road_trial as t  # noqa: E402

path = [(i, 0) for i in range(40)]


def test_reverse_then_forward_without_a_shortcut():
    s = t.Shuttle(path, path[-1])
    for n, p in enumerate(path[::-1] + path):
        assert s.guide(n / 3, p)["state"] == "follow"
    assert [r["direction"] for r in s.legs] == ["reverse", "forward"]
    assert s.report()["within_5"] == 80
    assert not s.stalls


def test_wrong_start_jump_drift_and_stall():
    with pytest.raises(ValueError):
        t.Shuttle(path, (18, 1))
    s = t.Shuttle(path, path[0])
    assert s.guide(1, path[-1])["state"] == "hold"
    assert s.guide(2, (1, -8))["state"] == "hold"
    assert not s.legs
    assert s.guide(11, (1, 0))["state"] == "follow"
    assert s.stalls == 1
    assert s.guide(16, (1, 0))["state"] == "hold"


def test_stale_frames_missing_party_and_enemies_block_motion():
    screen = SimpleNamespace(active=1, climbing=False, can_switch=True)
    o = SimpleNamespace(
        t=2,
        fresh=True,
        on_foot=True,
        screen=screen,
        health=0.99,
        boxes=[],
        arrows=[],
        refused="",
    )
    assert t.walkable(o, 2)
    assert not t.walkable(o, 1)
    screen.can_switch = False
    assert not t.walkable(o, 2)
    screen.can_switch = True
    o.arrows = [90]
    assert not t.walkable(o, 2)


def test_no_drive_when_the_key_would_turn_into_water():
    nav = SimpleNamespace(clear_segment=lambda a, b: False)
    assert t.safe_drive(nav, np.zeros(2), None, 45, 10) is None


def test_dry_alternative_has_to_follow_the_line(monkeypatch):
    nav = SimpleNamespace(clear_segment=lambda a, b: True)
    monkeypatch.setattr(
        t.drive.ex, "look_ahead", lambda c, w, *args: (0, 0 if w == 225 else 1)
    )
    line = [(-i, i) for i in range(7)]
    assert t.safe_drive(nav, np.zeros(2), None, 300, 0, line) == ("s+a", 225)
    assert (
        t.safe_drive(nav, np.zeros(2), None, 300, 0, [(i, -i) for i in range(7)])
        is None
    )


def test_control_gate_checks_more_than_timer():
    r = dict(
        seconds=300,
        stop="time is up",
        finish="safe",
        stalls=0,
        climbs=0,
        takeovers=0,
        deaths=0,
        walk_fixes=100,
        within_5=90,
        legs=[dict(direction="forward")],
    )
    assert t.passed(r)
    for k, v in dict(
        seconds=299,
        stalls=1,
        climbs=1,
        finish="unsafe",
        takeovers=1,
        deaths=1,
        within_5=89,
        legs=[dict(direction="reverse")],
    ).items():
        assert not t.passed({**r, k: v})


def test_rejoin_toward_progress_not_the_side_of_a_bend():
    line = [(i, 0) for i in range(20)]
    s = t.Shuttle(line, (0, 3))
    cue = s.guide(0.5, (0, 3))
    assert 0 < cue["target"][0] <= 7 and 45 < cue["bearing"] < 90
    assert s.index == 0 and not s.legs


def test_safety_detour_does_not_count_as_a_crossing():
    s = t.Shuttle(path, path[-1])
    for i, p in enumerate(path[:4:-1]):
        s.guide(0.4 * i, p)
    with pytest.raises(ValueError):
        s.rejoin(45, (15, 12))
    s.rejoin(46, (24, 1))
    assert s.forward and s.index == 24
    for i, p in enumerate(path[24:]):
        s.guide(46 + 0.4 * i, p)
    assert not s.legs and len(s.partial) == 1
    for i, p in enumerate(path[::-1]):
        s.guide(53 + 0.4 * i, p)
    assert [r["direction"] for r in s.legs] == ["reverse"]


def test_avoidance_turn_is_directional_and_never_earns_a_leg():
    s = t.Shuttle(path, path[-1])
    for i, p in enumerate(path[:15:-1]):
        s.guide(0.4 * i, p)
    assert not s.approaching((16, 0), path[0])
    assert s.approaching((15, 0), path[5])
    s.rejoin(10, (15, 0))
    assert not s.approaching((15, 0), path[5])
    for i, p in enumerate(path[15:]):
        s.guide(10 + 0.4 * i, p)
    assert len(s.partial) == 1 and not s.legs
