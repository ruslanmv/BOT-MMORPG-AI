"""Recordings on a drive picked in Settings: optional, additive, and this PC whenever the drive is not really there."""

import importlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from bot_mmorpg.plugins.platform_bridge import record_drive as rd  # noqa: E402

BIG = shutil._ntuple_diskusage(10**12, 10**11, 9 * 10**11)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC's data folder and two pretend USB drives, F: with somebody's own files on it."""
    data, plugged = tmp_path / "pc", {}
    data.mkdir()
    for letter in "FG":
        d = tmp_path / letter
        d.mkdir()
        plugged[letter + ":"] = d
    (tmp_path / "F" / "holiday.jpg").write_bytes(b"mine")
    find = lambda: [{"id": k, "path": str(v), "label": "USB"} for k, v in plugged.items()]  # noqa: E731  # fmt: skip
    monkeypatch.setattr(rd, "_windows_drives", find)
    monkeypatch.setattr(rd, "_other_drives", find)
    monkeypatch.setattr(rd.shutil, "disk_usage", lambda p: BIG)
    return data, plugged, tmp_path


def _record(root, game, name):
    d = Path(root) / "datasets" / game / name
    d.mkdir(parents=True)
    (d / "preprocessed_training_data-1.npy").write_bytes(b"x")
    return d


def test_nothing_picked_nothing_changes(pc):
    data, _, _ = pc
    assert rd.status(data)["save_to"] == str(data) and not rd.status(data)["why"]
    assert rd.roots(data) == [data] and not (data / "premium").exists()


def test_new_recordings_go_to_the_drive_and_other_files_stay(pc):
    data, _, tmp = pc
    s = rd.select(data, "F:")
    assert s["on_drive"] and s["save_to"] == str(tmp / "F" / rd.FOLDER)
    assert (tmp / "F" / "holiday.jpg").read_bytes() == b"mine"
    _record(data, "g", "old"), _record(s["save_to"], "g", "new")
    assert rd.find_recording(data, "g", "old") and rd.find_recording(data, "g", "new")
    # back to this PC, or to a second drive: what is on the first one stays listed
    assert rd.select(data, None)["save_to"] == str(data)
    assert rd.find_recording(data, "g", "new")
    assert rd.select(data, "G:")["on_drive"] and len(rd.roots(data)) == 3


def test_unplugged_full_or_another_stick_means_this_pc_with_a_reason(pc, monkeypatch):
    data, plugged, tmp = pc
    rd.select(data, "F:")
    (tmp / "F").rename(tmp / "away")
    s = rd.status(data)
    assert s["save_to"] == str(data) and "not plugged in" in s["why"]
    assert rd.roots(data) == [data]
    (tmp / "F" / rd.FOLDER).mkdir(parents=True)  # another stick, same letter
    assert "not plugged in" in rd.status(data)["why"]
    # ours comes back under another letter: found by its mark
    plugged["H:"] = tmp / "away"
    s = rd.status(data)
    assert s["on_drive"] and s["save_to"] == str(tmp / "away" / rd.FOLDER)
    monkeypatch.setattr(rd.shutil, "disk_usage", lambda p: BIG._replace(free=10**9))
    s = rd.status(data)
    assert s["save_to"] == str(data) and "almost full" in s["why"]


def test_only_drives_from_the_list_and_no_strange_names(pc):
    data, _, tmp = pc
    for bad in ("Z:", str(tmp), "../F", "F:\\Windows"):
        with pytest.raises(ValueError):
            rd.select(data, bad)
    assert not (data / "premium").exists()
    for name in ("..", "../x", "a/b", "C:x", ""):
        assert rd.find_recording(data, "g", name) is None


def test_a_broken_settings_file_means_this_pc(pc):
    data, _, _ = pc
    f = data / "premium" / "recordings_drive.json"
    f.parent.mkdir()
    for text in ("{", "[]", '{"selected": "x", "known": 3}', '{"known": [1, {}]}'):
        f.write_text(text)
        assert rd.status(data)["save_to"] == str(data) and rd.roots(data) == [data]


def test_the_sidecar_lists_and_registers_recordings_on_the_drive(pc, monkeypatch):
    data, _, _ = pc
    pytest.importorskip("fastapi")
    side = importlib.import_module("modelhub.tauri")
    sm = importlib.import_module("modelhub.session_manager")
    kept = []
    monkeypatch.setattr(sm, "register_dataset", lambda g, e: kept.append(e))
    drive = rd.select(data, "F:")["save_to"]
    _record(data, "g", "both"), _record(drive, "g", "both"), _record(drive, "g", "usb")
    rows = side._scan_all_datasets(data, "g")
    assert [r["id"] for r in rows] == ["both", "usb"]
    assert rows[0]["path"].startswith(data.as_posix())
    m = sm.SessionManager(data)
    m.recording_roots = lambda: side._recording_roots(data)
    m.begin_recording("g", "usb")
    entry = m.finalize_recording()
    assert Path(entry["path"]) == (Path(drive) / "datasets" / "g" / "usb").resolve()
    m.begin_recording("g", "both")
    assert Path(m.finalize_recording()["path"]) == Path("datasets/g/both")
    assert len(kept) == 2


def test_the_routes(pc):
    data, _, _ = pc
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from bot_mmorpg.plugins.ai_training.api import make_router
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(make_router(expected_token="t", data_root=lambda: data))
    c, h, u = TestClient(app), {"x-auth-token": "t"}, "/premium/recordings/drive"
    assert c.get(u).status_code == 401 and c.post(u, json={}).status_code == 401
    assert [d["id"] for d in c.get(u, headers=h).json()["drives"]] == ["F:", "G:"]
    assert c.post(u, headers=h, json={"drive": "F:"}).json()["on_drive"]
    r = c.post(u, headers=h, json={"drive": "/etc"})
    assert r.status_code == 422 and "not in the list" in r.json()["detail"]
    assert c.post(u, headers=h, json={"drive": None}).json()["save_to"] == str(data)


def test_the_real_drive_list_of_this_machine_works():
    """No pretend drives: the Windows calls run on the Windows machines that test this project."""
    for d in rd.drives():
        assert d["id"] and Path(d["path"]).is_dir() and 0 <= d["free"] <= d["total"]
        assert not (sys.platform == "win32" and d["id"] == "C:")


def test_the_app_asks_and_falls_back():
    rust = (ROOT / "src-tauri/src/main.rs").read_text(encoding="utf-8")
    assert "recording_root(&inner, &local_data_root(&app)).await" in rust
    assert rust.count("find_dataset_dir(&local_root, &gid,") == 3
    html = (ROOT / "tauri-ui/index.html").read_text(encoding="utf-8")
    pane = html.split('data-settings-pane="recordings"')[1].split("</section>")[0]
    assert "Nothing is moved or deleted" in pane and rd.FOLDER in pane
    js = (ROOT / "tauri-ui/js/recordings-settings.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and json.dumps("/premium/recordings/drive") in js
