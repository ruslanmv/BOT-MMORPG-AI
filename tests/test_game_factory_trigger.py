"""Factory routing on toy telemetry only. Never run the Warm Up comparison."""

import json
import sys
from types import SimpleNamespace

import pytest

from devtools.game_factory import cli
from devtools.trigger_rally import fetch, smoke, student, teacher


def test_preparation_binds_the_validated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "require_dev", lambda: None)
    source = {"engine_sha256": "v1"}
    monkeypatch.setattr(student, "_inputs", lambda: source)
    monkeypatch.setattr(smoke, "smoke", lambda: {"planned_route_pass": True})
    monkeypatch.setattr(teacher, "compare", lambda: {"ok": False})
    calls = []

    def learn(work):
        calls.append(work)
        return {"rows": 1}

    monkeypatch.setattr(student, "teach", learn)
    monkeypatch.setattr(student, "train", learn)
    with pytest.raises(ValueError, match="registration"):
        cli.run_rally("validate", tmp_path)
    assert cli.run_rally("register", tmp_path)["publish"] is False
    with pytest.raises(ValueError, match="teacher"):
        cli.run_rally("validate", tmp_path)
    with pytest.raises(ValueError, match="validation"):
        cli.run_rally("teach", tmp_path)
    monkeypatch.setattr(teacher, "compare", lambda: {"ok": True})
    assert cli.run_rally("validate", tmp_path)["verdict"] == "PASS"
    for stage in ("teach", "train"):
        assert cli.run_rally(stage, tmp_path)["rows"] == 1
    source["engine_sha256"] = "v2"
    with pytest.raises(ValueError, match="validated"):
        cli.run_rally("train", tmp_path)
    assert calls == [tmp_path / "trigger_rally"] * 2


def test_drive_uses_saved_student_and_returns_nonzero_on_miss(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(fetch, "require_dev", lambda: None)
    monkeypatch.setattr(sys, "argv", ["factory", "drive", "trigger_rally"])
    monkeypatch.delenv("BOTMMO_FACTORY_HOME", raising=False)
    monkeypatch.setattr(student, "WORK", tmp_path)
    calls = []

    def demo(work):
        calls.append(work)
        return {"times": [15, 30], "reset": True, "adjusted_s": 50}

    monkeypatch.setattr(student, "drive_student", demo)
    assert cli.main() == 1
    result = json.loads(capsys.readouterr().out)
    assert calls == [tmp_path] and result["verdict"] == "FAIL"
    assert result["runtime"] == "PSim" and not result["publish"]
    for stage in ("export", "verify-play"):
        with pytest.raises(ValueError, match="No Trigger Rally app player"):
            cli.run_rally(stage, tmp_path)


def test_archive_and_review_use_verified_trace_without_rescoring(tmp_path, monkeypatch):
    folder = tmp_path / "trigger_rally"
    path = folder / "report.json"
    monkeypatch.setattr(fetch, "require_dev", lambda: None)
    monkeypatch.setattr(student, "benchmark", lambda *_: pytest.fail("rescoring"))
    with pytest.raises(ValueError, match="No rescoring"):
        cli.run_rally("benchmark", tmp_path)
    cli.save(path, {"passed": True})
    monkeypatch.setattr(cli, "RALLY_REPORT", cli.sha(path))
    checked = []

    def trace(work):
        checked.append(work)
        return {"seed": 1, "trace_sha256": "verified"}

    monkeypatch.setattr(student, "trace", trace)
    report = cli.run_rally("benchmark", tmp_path)
    assert report["archived"] and not report["reran_drives"]
    assert cli.run_rally("trace", tmp_path)["trace_sha256"] == "verified"
    output = tmp_path / "review.mp4"

    def render(record, dest):
        assert record == folder / "trace.json" and dest == output
        return {"frames": 3}

    monkeypatch.setitem(
        sys.modules, "devtools.game_factory.rally_clip", SimpleNamespace(render=render)
    )
    out = cli.run_rally("prepare-video", tmp_path, output)
    assert not out["publish"] and out["clip"]["frames"] == 3
    assert checked == [folder] * 3
    output.touch()
    for bad in (folder / "x.mp4", output, tmp_path / "x.txt"):
        with pytest.raises(ValueError, match="MP4|mp4"):
            cli.run_rally("prepare-video", tmp_path, bad)
    path.write_text('{"passed":true,"changed":true}')
    for stage in ("benchmark", "trace", "prepare-video"):
        with pytest.raises(ValueError, match="No rescoring"):
            cli.run_rally(stage, tmp_path, output)
