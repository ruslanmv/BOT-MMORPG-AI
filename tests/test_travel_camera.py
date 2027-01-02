"""Forward camera, line steering and measurement. Never sends game input."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map"))
import check_camera as report  # noqa: E402
import road_trial as trial  # noqa: E402
from travel_camera import FollowCamera, Framing, road_heading, signed  # noqa: E402

ROAD = [(0, -i) for i in range(50)]


def test_stabilizer_uses_sent_turns_and_limits_false_compass_jump():
    c = FollowCamera()
    assert c.stabilize(358) == 358
    assert c.stabilize(70) == 1
    assert c.stabilize(280) == 358
    c.sent(Framing(8, 115), 358, 1)
    assert c.stabilize(8) == pytest.approx(8)


def test_no_sideways_chasing_or_shortcut_over_a_bend():
    nav = SimpleNamespace(clear_segment=lambda a, b: True)
    jag = [(0, 0), (1, 0), (1, -1), *ROAD[2:7]]
    cue = dict(target=jag[1])
    assert trial.steer_target(nav, (0, 0), jag, cue) == jag[-1]
    bend = [(i, 0) for i in range(4)] + [(3, -i) for i in range(1, 5)]
    assert trial.steer_target(nav, (0, 0), bend, cue) != bend[-1]
    nav.clear_segment = lambda a, b: False
    assert trial.steer_target(nav, (0, 0), jag, cue) == jag[1]


def test_smooth_through_north_and_ignore_jitter():
    camera = FollowCamera()
    for i, cam in enumerate((359, 3, 354, 6, 0, 3)):
        step = camera.plan(ROAD, i, True, cam, cam, i / 3)
        assert not step.dx
    step = camera.plan(ROAD, 8, True, 328, 328, 3)
    assert 0 < step.yaw <= 15 and not step.stationary
    camera.sent(step, 328, 3)
    assert camera.plan(ROAD, 9, True, 342, 342, 3.3).dx == 0
    assert camera.plan(ROAD, 10, True, 12, 12, 3.8).dx == 0


def test_anticipate_bend_without_following_one_pixel_zigzags():
    bend = ROAD[:20] + [(x, -19) for x in range(1, 21)]
    assert 0 < road_heading(bend, 15) < 90
    assert road_heading(bend, len(bend) - 1) == 90
    cam = FollowCamera()
    cam.plan(ROAD, 1, True, 0, 0, 0)
    frame = cam.plan(bend, 15, True, 0, 0, 0.3)
    assert 0 < frame.aim < road_heading(bend, 15)
    assert 0 < frame.yaw <= 15


def test_u_turn_is_one_slow_sweep_with_fresh_feedback():
    camera = FollowCamera()
    camera.plan(ROAD, 48, True, 0, 0, 0)
    step = camera.plan(ROAD[::-1], 0, False, 0, 0, 1)
    assert step.stationary and 1.5 < step.duration < 2
    calls = []

    def send(action, **args):
        calls.append((action, args))
        return {"ok": True, "moved": [step.dx, 0]}

    assert trial.apply_view(send, step, "s", 4)
    assert len(calls) == 1 and calls[0][0] == "mouse"
    assert calls[0][1]["dy"] == 0 and "keys" not in calls[0][1]
    camera.sent(step, 0, 1)
    with pytest.raises(ValueError, match="unconfirmed"):
        camera.plan(ROAD[::-1], 0, False, 189, 0, 3)
    assert not camera.plan(ROAD[::-1], 0, False, 186, 186, 4).dx


def test_repeated_small_unobserved_turns_stop():
    camera = FollowCamera()
    for t in range(3):
        frame = camera.plan(ROAD, t, True, 30, 30, t)
        camera.sent(frame, 30, t)
    with pytest.raises(ValueError, match="unconfirmed"):
        camera.plan(ROAD, 4, True, 30, 30, 4)


def test_refused_or_missing_turn_does_not_count():
    for result in ({"ok": False}, {"ok": True}, {"ok": True, "turned": 1}):
        assert not trial.apply_view(lambda *a, **k: result, Framing(90, 92), "w", 2)
    assert not trial.apply_view(
        lambda *a, **k: {"ok": True}, Framing(0, 640, True), "", 3
    )


def test_check_dry_at_start_middle_and_end_and_no_backpedalling(monkeypatch):
    nav = SimpleNamespace(clear_segment=lambda a, b: True)
    for blocked in (0, 6, 12):
        monkeypatch.setattr(
            trial.drive.ex, "look_ahead", lambda c, w, *a: (0, int(w == blocked))
        )
        assert trial.safe_drive(nav, np.zeros(2), None, 6, 0, yaw=12) is None
    monkeypatch.setattr(trial.drive.ex, "look_ahead", lambda *a: (0, 0))
    assert trial.safe_drive(nav, np.zeros(2), None, 180, 0, front=True) is None
    assert trial.safe_drive(nav, np.zeros(2), None, 180, 0) == ("s", 180)


def test_short_check_is_partial_and_does_not_relax_normal_start():
    with pytest.raises(ValueError):
        trial.Shuttle(ROAD, ROAD[30])
    with pytest.raises(ValueError):
        trial.Shuttle.camera_check(ROAD, (6, -30))
    s = trial.Shuttle.camera_check(ROAD, ROAD[30])
    for i, p in enumerate(ROAD[30:]):
        s.guide(i / 3, p)
    assert s.partial and not s.legs and not s.forward


def test_score_from_motion_excludes_stops_holds_and_turnarounds():
    rows = [
        dict(t=i * 0.5, pos=p, forward=True, key="w", cam=359)
        for i, p in enumerate(ROAD[:6])
    ]
    assert report.summary(rows)["within_30"] == 3
    assert abs(signed(report.travel(rows, 0))) < 1
    for change in ({"key": ""}, {"forward": False}, {"t": 4}):
        broken = rows.copy()
        broken[2] = dict(rows[2], **change)
        assert report.travel(broken, 0) is None
    assert report.measure(rows, {0: 180})["median"] == 180
