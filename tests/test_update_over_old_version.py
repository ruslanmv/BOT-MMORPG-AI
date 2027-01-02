"""An update must run the new version's code and keep the player's files (found 2027-01-02, before v2.0.13)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RS = (ROOT / "src-tauri/src/main.rs").read_text(encoding="utf-8")


def _body(start: str, end: str) -> str:
    return RS.split(start, 1)[1].split(end, 1)[0]


def test_the_unpacked_python_is_replaced_when_the_app_has_another_version():
    ensure = _body("fn ensure_python_env(", "fn build_python_script_command")
    assert "runtime_is_from_another_version(&local_py_dir, id)" in ensure
    assert "replace_runtime(" in ensure
    # both ways of unpacking leave the mark, or every start would unpack again
    assert ensure.count("fs::write(local_py_dir.join(RUNTIME_MARK), id)") == 2


def test_repair_runtime_stops_the_backend_and_tells_the_truth():
    repair = _body("async fn repair_runtime(", "fn retire_shadowing_torch")
    assert "stop_sidecar_inner" in repair and "restart_sidecar(" in repair
    assert ".bot_extract_marker" not in RS  # nothing ever read that file
    assert "could not be replaced" in repair


def test_the_code_check_sees_old_and_missing_files(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "code_check", ROOT / "scripts/installed_code_check.py"
    )
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    new, old = tmp_path / "new", tmp_path / "old"
    new.mkdir(), old.mkdir()
    (new / "same.py").write_bytes(b"a = 1\nb = 2\n")
    (old / "same.py").write_bytes(b"a = 1\r\nb = 2\r\n")
    (new / "play.py").write_text("v = 2")
    (old / "play.py").write_text("v = 1")
    (new / "store.py").write_text("")
    assert check.differences(old, new) == ["different: play.py", "missing: store.py"]


def test_ci_updates_over_the_last_release():
    ci = (ROOT / ".github/workflows/build-windows-installer.yml").read_text(
        encoding="utf-8"
    )
    assert "gh release download" in ci and "-UpdateFrom" in ci
