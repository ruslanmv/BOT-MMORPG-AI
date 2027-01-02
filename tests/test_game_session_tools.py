"""The connector's live game-session tools, without a game: they are listed, refuse without a session, and read a job."""

import importlib.util
import json
from pathlib import Path

import pytest

FILE = (
    Path(__file__).resolve().parents[1] / "devtools" / "claude_connector" / "server.py"
)


@pytest.fixture
def srv(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("connector_server_game", FILE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "GAME_DIR", tmp_path / "game")
    monkeypatch.setattr(m, "HOST_DIR", tmp_path / "host")
    return m


def test_the_tools_are_listed(srv):
    assert {
        "game_session",
        "game_readiness",
        "game_state",
        "game_explore",
        "game_job",
        "game_map",
    } <= set(srv.TOOLS)


def test_readiness_does_not_capture_for_another_game_or_active_job(srv, monkeypatch):
    srv.GAME_DIR.mkdir()
    (srv.GAME_DIR / "calibration.json").touch()
    helper = {"exe": "other.exe", "current": True}
    monkeypatch.setattr(srv, "_host_ready", lambda: helper)
    monkeypatch.setattr(srv.shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(srv, "_outdoor", lambda *a, **kw: pytest.fail("capture"))
    assert srv.t_game_readiness({})["party"] is None
    helper["exe"] = "GenshinImpact.exe"
    job = srv.GAME_DIR / "explore-test"
    job.mkdir()
    (job / "pid").touch()
    monkeypatch.setattr(srv, "_game_running", lambda _: True)
    assert srv.t_game_readiness({})["party"] is None
    monkeypatch.setattr(srv, "_game_running", lambda _: False)
    party = {"health": [0.99, 1, 1, 1], "full": False, "trial_98": True}
    monkeypatch.setattr(srv, "_outdoor", lambda *a, **kw: json.dumps(party))
    assert srv.t_game_readiness({})["party"] == party


def test_without_a_session_nothing_moves(srv):
    assert srv.t_game_session({"action": "status"}) == {
        "helper": None,
        "running": False,
    }
    for fn, args in ((srv.t_game_state, {}), (srv.t_game_explore, {"steps": 3})):
        with pytest.raises(srv.ToolError):
            fn(args)


def test_stop_leaves_a_stop_file_for_the_helper(srv):
    assert srv.t_game_session({"action": "stop"}) == {"stopping": True}
    assert (srv.HOST_DIR / "stop").exists()


def test_a_job_is_read_back_and_a_map_needs_a_finished_recording(srv):
    d = srv.GAME_DIR / "explore-0101000000"
    d.mkdir(parents=True)
    rows = [{"step": i, "moved_px": 3.0, "way": 0} for i in range(4)]
    (d / "steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "log.txt").write_text(
        '{"stopped": "all steps done", "steps": 4, "farthest_px": 12.0}\n'
    )
    r = srv.t_game_job({"job": d.name})
    assert (
        r["steps"] == 4
        and r["walked_px"] == 12.0
        and r["end"]["stopped"] == "all steps done"
        and not r["running"]
    )
    with pytest.raises(srv.ToolError):
        srv.t_game_map({"job": d.name})


def test_only_a_plain_program_name_goes_into_the_administrator_command(srv):
    assert srv._plain_exe("GenshinImpact.exe") == "GenshinImpact.exe"
    for bad in ("x.exe'; calc; '.exe", "..\\a.exe", "a.exe -x", "", "$(calc).exe"):
        with pytest.raises(srv.ToolError):
            srv._plain_exe(bad)


def test_a_finished_job_never_counts_as_running_even_if_its_number_was_reused(
    srv, monkeypatch
):
    d = srv.GAME_DIR / "explore-0101000001"
    d.mkdir(parents=True)
    (d / "pid").write_text("4")
    (d / "log.txt").write_text('{"stopped": "all steps done", "steps": 1}\n')
    monkeypatch.setattr(
        srv, "_alive", lambda pid: True
    )  # another program has that number now
    assert not srv._game_running(d) and not srv.t_game_job({"job": d.name})["running"]


def test_the_explorer_options_for_pictures_are_checked_first(
    srv, tmp_path, monkeypatch
):
    monkeypatch.setattr(srv, "WAY_EYES", tmp_path / "way_eyes.pt")
    assert srv._explore_extras({}) == []
    assert srv._explore_extras({"meetings": True}) == ["--meetings"]
    got = srv._explore_extras({"defend_slot": 2, "fighter_level": 20})
    assert got == ["--defend", "2", "--level", "20"]
    for half in ({"defend_slot": 2}, {"fighter_level": 20}, {"defend_slot": 5, "fighter_level": 20}, {"defend_slot": True, "fighter_level": 20}):  # fmt: skip
        with pytest.raises(srv.ToolError):
            srv._explore_extras(half)
    for bad in (
        {"tries": "../x"},
        {"tries": "--fight"},
        {"looks": 5},
        {"way_eyes": True},
    ):
        with pytest.raises(srv.ToolError):
            srv._explore_extras(bad)
    (tmp_path / "way_eyes.pt").touch()
    got = srv._explore_extras({"tries": "mondstadt", "looks": 80, "way_eyes": True})
    assert got == ["--tries", "mondstadt", "--looks", "80.0", "--way-eyes", str(tmp_path / "way_eyes.pt")]  # fmt: skip


def test_every_explorer_option_of_the_tool_exists_in_the_explorer(srv):
    """2026-12-27: the PC was asked for --tries pictures, but the tool could not pass it on."""
    code = (srv.OUTDOOR / "drive_explore.py").read_text(encoding="utf-8")
    for flag in ("still-camera", "tries", "looks", "way-eyes", "meetings", "defend", "level", "teleport", "pictures", "healer", "fight", "chests", "items"):  # fmt: skip
        assert f'"--{flag}"' in code
        name = {"healer": "healer_slot", "defend": "defend_slot", "level": "fighter_level"}.get(flag, flag.replace("-", "_"))  # fmt: skip
        assert name in srv.TOOLS["game_explore"]["spec"]["inputSchema"]["properties"]  # fmt: skip


def test_a_crashed_exploration_does_not_count_as_running(srv, tmp_path, monkeypatch):
    """Night of 2026-12-28: a run crashed in the afternoon, Windows gave its number away, and no new run could start."""
    import os
    import time

    monkeypatch.setattr(srv, "_alive", lambda pid: True)
    (tmp_path / "pid").write_text("21456")
    log = tmp_path / "log.txt"
    log.write_text("walking\n")
    assert srv._game_running(tmp_path)
    log.write_text("walking\nTraceback (most recent call last):\n  File x\nJSONDecodeError: no\n")  # fmt: skip
    assert srv._game_running(tmp_path)  # just now: it may only have said so
    os.utime(log, (time.time() - 600,) * 2)
    assert not srv._game_running(tmp_path)
    log.write_text("walking\n")  # killed without a word
    assert srv._game_running(tmp_path)
    os.utime(log, (time.time() - 700,) * 2)
    assert not srv._game_running(tmp_path)
    (tmp_path / "steps.jsonl").write_text("{}\n")  # but it still walks
    assert srv._game_running(tmp_path)
