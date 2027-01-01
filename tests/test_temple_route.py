"""One-way Test 01, using numeric routes and artificial HUDs only."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools/outdoor_map"))
import road_trial as trial  # noqa: E402
import temple_route as t  # noqa: E402
import temple_check  # noqa: E402
import temple_session  # noqa: E402


def test_reproduction_defaults_are_offline_and_live_needs_two_explicit_options():
    assert "--live" not in temple_session.command([])
    assert "--live" not in temple_session.command(["replay", "--trial", "trial"])
    for args in (["walk"], ["stage"], ["replay", "--live"], ["--live"]):
        with pytest.raises(SystemExit):
            temple_session.command(args)
    assert "--stage" in temple_session.command(["stage", "--live"])
    assert "--stage" not in temple_session.command(["walk", "--live"])


@pytest.mark.parametrize("heading", [0, 3, 141, 270, 357])
def test_cone_over_bright_land_and_missing_cone(heading):
    y, x = np.mgrid[-96:96, -96:96]
    theta = np.degrees(np.arctan2(x, -y))
    background = np.where(abs(theta - 65) < 35, 174, 90).astype(np.uint8)
    observed = background.copy()
    observed[abs((theta - heading + 180) % 360 - 180) < 45] += 18
    observed[27:50, 134:154] = 255
    scores = t.cone_scores(
        cv2.cvtColor(observed, cv2.COLOR_GRAY2BGR), background, (96, 96), 1
    )
    assert abs((3 * int(np.argmax(scores)) - heading + 180) % 360 - 180) <= 6
    with pytest.raises(ValueError):
        t.cone_scores(
            cv2.cvtColor(background, cv2.COLOR_GRAY2BGR), background, (96, 96), 1
        )


def test_sharp_turn_then_complete_trace_on_synthetic_positions():
    trace = json.loads(t.TRACE.read_text())
    for first in (trace["checkpoints"][-3], 0):
        points = np.array(trace["points"][first:]) * 0.807
        original = [n - first for n in trace["checkpoints"] if n >= first]
        path, stops = t.densify(points, original)
        assert np.allclose(np.array(path)[stops], points[original])
        assert max(math.dist(a, b) for a, b in zip(path, path[1:])) <= 1.00001
        s = trial.Shuttle(path, path[0], stops)
        for i, p in enumerate(path):
            cue = s.guide(i / 3, p)
            if cue["state"] != "follow":
                break
        assert cue["state"] == "arrived" and s.forward and len(s.visits) == len(stops)
        assert all(v["gap"] <= 4 for v in s.visits)


def test_wrong_endpoint_missed_checkpoint_and_displaced_party():
    path = [(i, 0) for i in range(30)]
    with pytest.raises(ValueError):
        trial.Shuttle(path, path[-1], [0, 29])
    with pytest.raises(ValueError):
        trial.Shuttle(path, path[0], [0, 15, 12, 29])
    s = trial.Shuttle(path, path[0], [0, 7, 29])
    s.guide(0, path[0])
    s.rejoin(1, path[1])
    assert s.forward
    with pytest.raises(ValueError):
        s.rejoin(2, path[-1])
    assert s.guide(3, path[13])["reason"] == "missed checkpoint"
    assert len(s.visits) == 1


def test_reject_incomplete_trace_and_missing_or_bad_camera_scores():
    data = dict(
        stop="arrived",
        checkpoints=[{}, {}],
        seconds=31,
        finish="safe",
        stalls=0,
        climbs=0,
        deaths=0,
        takeovers=0,
        teleports=0,
        within_5=60,
        walk_fixes=60,
        camera=dict(samples=52, meets_angles=True, backward=0, max_walking_yaw=14),
    )
    assert trial.temple_passed(data, 2)
    assert not trial.temple_passed(data, 8)
    for field in ("stalls", "climbs", "deaths", "takeovers", "teleports"):
        assert not trial.temple_passed(dict(data, **{field: 1}), 2)
    for edit in (dict(samples=3), dict(meets_angles=False), dict(backward=1)):
        assert not trial.temple_passed(
            dict(data, camera=dict(data["camera"], **edit)), 2
        )


def test_map_scale_and_rotation_rejection():
    rng = np.random.default_rng(128)
    src = rng.integers(0, 255, (192, 192, 3), dtype=np.uint8)
    dst = cv2.resize(src, (384, 384))
    assert t.fit(src, dst).scale == pytest.approx(2, abs=0.02)
    with pytest.raises(ValueError):
        t.fit(src, cv2.rotate(dst, cv2.ROTATE_90_CLOCKWISE))
    with pytest.raises(ValueError):
        t.fit(src, np.zeros_like(dst))


def test_no_gap_or_water_on_approach():
    n = t.TempleMap.__new__(t.TempleMap)
    n.lane = [(5, 2)]
    n.clear_segment = lambda a, b: True
    assert n.approach((0, 0), [(i, 0) for i in range(6)])[-1] == (5, 2)
    with pytest.raises(ValueError):
        n.approach((0, 0), [(0, 0), (5, 0)])
    n.clear_segment = lambda a, b: False
    with pytest.raises(ValueError):
        n.approach((0, 0), [(i, 0) for i in range(6)])


def test_stage_back_along_same_short_segment():
    n = t.TempleMap.__new__(t.TempleMap)
    n.lane = [(i, 0) for i in range(20)]
    n.clear_segment = lambda a, b: True
    assert n.approach((7, 0), []) == n.lane[7::-1]
    s = trial.Shuttle(n.lane, n.lane[0], [0, 19], staging=True)
    for i in range(17):
        assert s.guide(i / 3, n.lane[i])["state"] == "follow"
    assert s.guide(6, n.lane[17])["state"] == "arrived"
    assert [v["point"] for v in s.visits] == ["approach", "A"]


def test_road_center_improves_clearance_without_moving_the_scored_path():
    n = t.TempleMap.__new__(t.TempleMap)
    n.path = [(i, 10) for i in range(10, 45)]
    n.road = np.zeros((30, 55), bool)
    n.road[9:16, :] = True
    n.ratio = np.ones(2)
    n.project = np.asarray
    n.clear_segment = lambda p, q: True
    lane = n.centerline()
    assert lane[10][1] == pytest.approx(12)
    assert n.path[10] == (20, 10)
    assert all(math.dist(a, b) <= 3.01 for a, b in zip(n.path, lane))
    n.clear_segment = lambda p, q: False
    assert n.centerline() == n.path


def test_combat_eyes_block_walking_on_real_detector_signals():
    engine = trial.drive.survival_engine
    blank = np.full((1080, 1920, 3), (150, 120, 60), np.uint8)
    assert not engine.healthbar.find(
        blank, engine.BAR
    ) and not engine.red_arrows.arrows(blank)
    cv2.circle(blank, (761, 908), 9, (99, 87, 255), -1)
    assert engine.red_arrows.arrows(blank)
    cv2.rectangle(blank, (630, 250), (734, 255), (70, 70, 250), -1)
    assert engine.healthbar.find(blank, engine.BAR)


def test_offline_replay_requires_real_endpoint_even_if_the_summary_says_pass(tmp_path):
    n = t.TempleMap.__new__(t.TempleMap)
    n.path = [(i, 0) for i in range(45)]
    n.stops = [0, 44]
    rows = [
        dict(
            event="start",
            route="Test 01",
            combat=True,
            enemy_detection=True,
            follow_camera=True,
        )
    ]
    rows += [
        dict(t=i * 0.4, event="walk", key="w", pos=p, forward=True, cam=90)
        for i, p in enumerate(n.path[:-1])
    ]
    rows.append(dict(t=18, event="arrived", pos=n.path[-1]))
    result = dict(
        camera=temple_check.check_camera.summary(rows),
        stop="arrived",
        checkpoints=[{}, {}],
        seconds=19,
        finish="safe",
        stalls=0,
        climbs=0,
        deaths=0,
        takeovers=0,
        teleports=0,
        within_5=45,
        walk_fixes=45,
    )
    (tmp_path / "result.json").write_text(json.dumps(result))
    for pos, passed in [(n.path[-1], True), (n.path[0], False)]:
        rows[-1]["pos"] = pos
        (tmp_path / "walk.jsonl").write_text("\n".join(map(json.dumps, rows)))
        assert temple_check.inspect_walk(tmp_path, n)["verified"] is passed


def test_offline_detector_counts_any_signal_once_per_encounter(tmp_path):
    meeting = tmp_path / "test"
    meeting.mkdir()
    (meeting / "meeting.json").write_text("{}")
    frame = np.full((720, 1280, 3), (150, 120, 60), np.uint8)
    cv2.rectangle(frame, (420, 170), (486, 174), (70, 70, 250), -1)
    for i in (1, 2):
        cv2.imwrite(str(meeting / f"{i}.jpg"), frame)
    result = temple_check.encounter_signals(tmp_path)
    assert result["frames"] == result["bars"] == 2
    assert result["with_signal"] == 1
