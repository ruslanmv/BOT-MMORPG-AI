"""PC summaries and preconditions. No game, recorder, process or input device."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

LAB = Path(__file__).resolve().parents[1] / "devtools" / "learning_lab"


def _module(name):
    spec = importlib.util.spec_from_file_location(name, LAB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guard = _module("guarded_run")
restore = _module("restore_team")


def _end():
    return {
        "stopped": "time is up",
        "needs_person": None,
        "engine": {
            "health_samples": 7,
            "lowest_health": 0.37,
            "state": "EXPLORE",
            "team_up": {i: True for i in range(1, 5)},
            "takeovers": 0,
            "threats": 2,
            "won": 1,
            "gone_unconfirmed": 1,
            "retreats": 0,
            "team": {"fell": 0, "healed": 1, "heal_failed": 0},
        },
    }


def _screen():
    return SimpleNamespace(
        active=1,
        can_switch=True,
        members={i: SimpleNamespace(up=True, health=1.0) for i in (2, 3, 4)},
    )


def test_engine_record_survives_json_and_overrides_front_hp_and_old_fields():
    end = _end()
    end["fights"] = 0
    end["engine"]["team"].update(fell=1, heal_failed=1)
    result = guard.engine_result(json.loads(json.dumps(end)))
    assert result["status"] == "failed"
    assert result["deaths"] == result["heal_failed"] == result["fights"]["won"] == 1
    assert result["fights"]["threats"] == 2
    assert result["lowest_health"] == 0.37


@pytest.mark.parametrize(
    "end",
    [
        None,
        {},
        {"engine": None},
        {"engine": {"team": []}},
        {"engine": {"lowest_health": 1.0}},
    ],
)
def test_no_report_does_not_certify_survival(end):
    result = guard.engine_result(end)
    assert result["status"] == "incomplete"
    assert result["deaths"] is result["lowest_health"] is None


def test_partial_evidence_keeps_a_confirmed_casualty():
    result = guard.engine_result({"engine": {"team": {"fell": 1}}})
    assert result["status"] == "failed" and result["deaths"] == 1


@pytest.mark.parametrize(
    "hp,count", [(1.0, 0), (None, 1), (float("nan"), 1), (0.4, False)]
)
def test_missing_samples_do_not_mean_full_health(hp, count):
    end = _end()
    end["engine"].update(lowest_health=hp, health_samples=count)
    result = guard.engine_result(end)
    assert result["status"] == "incomplete"
    assert result["lowest_health"] is result["deaths"] is None


@pytest.mark.parametrize("up,status", [(False, "failed"), (None, "incomplete")])
def test_all_four_slots_must_be_accounted_for(up, status):
    end = _end()
    end["engine"]["team_up"][4] = up
    r = guard.engine_result(end)
    assert r["status"] == status and r["deaths"] is None


def test_only_a_complete_report_counts_as_complete():
    end = _end()
    assert guard.engine_result(end)["status"] == "complete"
    assert guard.engine_result(end)["deaths"] == 0
    end["stopped"] = "error: lost screen"
    assert guard.engine_result(end)["status"] == "incomplete"
    end["needs_person"] = "please take over"
    assert guard.engine_result(end)["status"] == "failed"
    end = _end()
    end["engine"]["team"]["heal_failed"] = 1
    assert guard.engine_result(end)["status"] == "failed"


def test_full_team_verification_needs_the_front_and_three_others():
    screen = _screen()
    assert restore.verified_team(screen, 1.0)
    assert not restore.verified_team(screen, 0.99)
    screen.members[3].health = 0.94
    assert not restore.verified_team(screen, 1.0)
    screen.members[3].health = 1.0
    screen.members[3].up = None
    assert not restore.verified_team(screen, 1.0)
    assert not restore.verified_team(SimpleNamespace(active=None, can_switch=True), 1.0)


@pytest.mark.parametrize("invalid", [False, "", [], 0])
def test_ambiguous_handoff_cannot_certify_completion(invalid):
    end = _end()
    end["needs_person"] = invalid
    assert guard.engine_result(end)["status"] == "incomplete"


@pytest.fixture()
def pc(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "HERE", tmp_path / "devtools" / "learning_lab")
    # All device calls are intercepted, including the module lookup by absolute path.
    mods = {
        name: Mock()
        for name in (
            "team",
            "calibrate",
            "host",
            "cv2",
            "explore_live",
            "teleport",
            "places",
            "statue",
        )
    }
    for name, mod in mods.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setitem(sys.modules, "restore_team", restore)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(
        guard, "time", SimpleNamespace(sleep=lambda _: None, time=lambda: 0)
    )
    monkeypatch.setattr(restore, "time", guard.time)
    monkeypatch.chdir(tmp_path)
    server = Mock()
    server._running_exploration.return_value = None
    loader = Mock()
    loader.util.module_from_spec.return_value = server
    monkeypatch.setattr(guard, "importlib", loader)
    process = Mock()
    process.Popen.return_value.wait.return_value = 0
    process.run.return_value = SimpleNamespace(stdout="{}", returncode=0)
    monkeypatch.setattr(guard, "subprocess", process)
    screen = _screen()
    mods["team"].Reader.return_value.read.return_value = screen
    mods["explore_live"].health.return_value = 1.0
    mods["host"].send.return_value = {"ok": True}
    mods["teleport"].go.return_value = {"ok": True, "walking": True}
    mods["statue"].jump.return_value = {"ok": True, "walking": True}
    server.t_game_explore.return_value = {"job": "mock"}
    return SimpleNamespace(
        **mods,
        server=server,
        process=process,
        screen=screen,
        args=[
            "--explorer",
            str(tmp_path),
            "--videos",
            str(tmp_path),
            "--stand-slot",
            "1",
        ],
    )


@pytest.mark.parametrize("fallen", [False, True])
def test_stand_mode_leaves_the_engine_in_charge(pc, capsys, fallen):
    end = _end()
    end["engine"]["team"]["fell"] = int(fallen)
    pc.server.t_game_job.side_effect = [
        {"running": True},
        {"running": True},
        {"running": False, "end": end},
    ]
    pc.explore_live.health.side_effect = [1.0, 0.04, 0.04]
    code = guard.main(pc.args + ["--low", "0.10"])
    output = capsys.readouterr()
    assert "Ignoring --low" in output.err
    result = json.loads(output.out.splitlines()[-1])["result"]
    assert code == int(fallen)
    assert result["deaths"] == int(fallen)
    assert result["guard_rescue"] is None
    assert [c.args[0] for c in pc.host.send.call_args_list] == ["screenshot"]
    pc.process.run.assert_not_called()


@pytest.mark.parametrize("value", [None, False, 0.979, 1.01, float("nan")])
def test_trial_checks_each_reading(pc, value):
    assert not restore.verified_team(pc.screen, value, 0.98)
    pc.screen.members[4].health = value
    assert not restore.verified_team(pc.screen, 0.98, 0.98)


@pytest.mark.parametrize("option", ["--restore", "--known-start", "--leave-exhausted"])
def test_nothing_is_pressed_while_another_run_controls_the_game(pc, capsys, option):
    pc.server._running_exploration.return_value = "explore-1"
    assert guard.main(pc.args + [option]) == 1
    assert "still running: explore-1" in capsys.readouterr().out
    pc.host.send.assert_not_called()
    pc.process.run.assert_not_called()
    pc.teleport.go.assert_not_called()
    pc.server.t_game_explore.assert_not_called()


def test_mixed_checkout_is_refused_before_any_input(pc, tmp_path):
    with pytest.raises(SystemExit):
        guard.main(pc.args + ["--explorer", str(tmp_path / "other")])
    pc.host.send.assert_not_called()
    pc.server.t_game_explore.assert_not_called()


def test_trial_is_explicit_and_inclusive(pc):
    pc.explore_live.health.return_value = 0.98
    pc.screen.members[3].health = 0.98
    assert guard.main(pc.args) == 1
    pc.server.t_game_explore.assert_not_called()
    pc.server.t_game_job.return_value = {"running": False, "end": _end()}
    assert guard.main(pc.args + ["--start-health", "98"]) == 0
    pc.server.t_game_explore.assert_called_once()
    pc.screen.members[3].up = False
    assert not restore.verified_team(pc.screen, 1.0, 0.98)


@pytest.mark.parametrize("landing", ["fresh", "exhausted", "unreadable", "menu"])
def test_quiet_escape_before_recording(pc, tmp_path, landing):
    reader = tmp_path / ".dev-data" / "venv-ocr" / "Scripts" / "python.exe"
    reader.parent.mkdir(parents=True)
    reader.touch()
    areas = SimpleNamespace(area=0, done=[0], on_the_way=False)
    pc.teleport.Areas.return_value = areas

    def land(*args, **kwargs):
        assert kwargs["safe"] is pc.places.outside.return_value
        assert kwargs["known"] is False
        if landing != "exhausted":
            areas.area = 1
        if landing == "unreadable":
            pc.screen.members[3].health = None
        return {"ok": True, "walking": landing != "menu"}

    pc.teleport.go.side_effect = land
    pc.server.t_game_job.return_value = {"running": False, "end": _end()}
    assert guard.main(pc.args + ["--leave-exhausted"]) == int(landing != "fresh")
    pc.teleport.go.assert_called_once()
    assert pc.server.t_game_explore.called == (landing == "fresh")
    assert pc.process.Popen.called == (landing == "fresh")


@pytest.mark.parametrize(
    "why,walking,allowed",
    [
        ("no waypoint in a place known to be quiet", True, True),
        ("no distant waypoint (3 on screen)", True, True),
        ("no distant waypoint", False, False),
        ("the helper refused the click", True, False),
    ],
)
def test_statue_fallback_only_for_no_destination(pc, tmp_path, why, walking, allowed):
    reader = tmp_path / ".dev-data" / "venv-ocr" / "Scripts" / "python.exe"
    reader.parent.mkdir(parents=True)
    reader.touch()
    areas = SimpleNamespace(area=0, done=[0], on_the_way=False)
    pc.teleport.Areas.return_value = areas
    pc.teleport.NO_WAY = "no distant waypoint"
    pc.teleport.go.return_value = {"ok": False, "walking": walking, "why": why}

    def statue(*args, **kwargs):
        assert args[7] is pc.places.outside.return_value
        areas.area = 1
        return {"ok": True, "walking": True}

    pc.statue.jump.side_effect = statue
    pc.server.t_game_job.return_value = {"running": False, "end": _end()}
    assert guard.main(pc.args + ["--leave-exhausted"]) == int(not allowed)
    assert pc.statue.jump.called == allowed
    assert pc.server.t_game_explore.called == allowed


def test_fresh_area_needs_no_jump(pc):
    pc.teleport.Areas.return_value = SimpleNamespace(area=1, done=[0])
    pc.server.t_game_job.return_value = {"running": False, "end": _end()}
    assert guard.main(pc.args + ["--leave-exhausted"]) == 0
    pc.teleport.go.assert_not_called()


def test_restore_does_not_certify_health_after_teleport(pc):
    pc.screen.members[4].health = 0.7
    assert guard.main(pc.args + ["--restore", "--known-start"]) != 0
    pc.teleport.go.assert_called_once()
    pc.server.t_game_explore.assert_not_called()
    pc.process.Popen.assert_not_called()


def test_missing_final_record_causes_a_nonzero_exit(pc):
    pc.server.t_game_job.return_value = {"running": False, "end": None}
    assert guard.main(pc.args) != 0
    assert pc.process.Popen.return_value.wait.call_args.kwargs["timeout"] >= 310


def test_a_failed_switch_never_casts_with_another_member(pc, tmp_path):
    # The mock always shows slot 1 even when a switch request was accepted.
    assert restore.main(["--explorer", str(tmp_path)]) != 0
    assert all(
        c.kwargs.get("name") not in ("e", "q") for c in pc.host.send.call_args_list
    )


def test_real_engine_report_uses_same_fields(monkeypatch):
    pytest.importorskip("cv2")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.syspath_prepend(str(LAB.parent / "survival"))
    import engine

    e = engine.Engine(None, None, None)
    screen = engine.tm.Screen(active=1, can_switch=True)
    screen.members[1] = engine.tm.Member()
    for slot in (2, 3, 4):
        screen.members[slot] = engine.tm.Member(1.0, True)
    e.mind.step(engine.Obs(0.0, health=1.0, screen=screen))
    end = {"engine": e.says(), "needs_person": None, "stopped": "time is up"}
    result = guard.engine_result(json.loads(json.dumps(end)))
    assert result["status"] == "complete" and result["deaths"] == 0
    assert result["fights"]["threats"] == result["fights"]["won"] == 0
    screen.members[4] = engine.tm.Member(None, False)
    for t in (0.25, 1.0):
        e.mind.step(engine.Obs(t, health=1.0, screen=screen))
    end["engine"] = e.says()
    r = guard.engine_result(json.loads(json.dumps(end)))
    assert r["status"] == "failed"
    assert r["deaths"] == 1


def test_no_default_active_guard(pc):
    with pytest.raises(SystemExit):
        guard.main(pc.args[:-2])
    pc.server.t_game_explore.assert_not_called()
    pc.host.send.assert_not_called()


@pytest.mark.parametrize("fallen", [False, True])
def test_recorder_start_failure_still_monitors_the_job(pc, capsys, fallen):
    end = _end()
    end["engine"]["team"]["fell"] = int(fallen)
    pc.process.Popen.side_effect = OSError("no video")
    pc.server.t_game_job.side_effect = [
        {"running": True},
        {"running": False, "end": end},
    ]
    assert guard.main(pc.args) != 0
    assert pc.server.t_game_job.call_count == 2
    r = json.loads(capsys.readouterr().out.splitlines()[-1])["result"]
    assert r["recording"] == "failed"
    assert r["deaths"] == int(fallen)
    assert r["status"] == ("failed" if fallen else "incomplete")
