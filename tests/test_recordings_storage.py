"""Settings -> Recordings drive: an optional folder (USB3 / SSD) for NEW recordings. Additive only: moves nothing."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training import storage

ROOT = Path(__file__).resolve().parents[1]


def _recording(root: Path, dataset_id: str, game: str = "my game", created: float = 1.0) -> Path:  # fmt: skip
    folder = root / dataset_id
    folder.mkdir(parents=True)
    man = {"dataset_id": dataset_id, "game": game, "created_at": created,
           "episodes": [{"episode_id": "ep0", "frames": 60}],
           "mmorpg_actions": {"space": "keys", "actions": ["W", "A"]}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return folder


@pytest.fixture
def data_root(tmp_path):
    d = tmp_path / "app"
    d.mkdir()
    return d


@pytest.fixture
def usb(tmp_path):
    return tmp_path / "usb" / "botmmo-recordings"


def test_nothing_chosen_keeps_the_normal_folder(data_root):
    normal = data_root / "premium" / "datasets"
    assert storage.load(data_root) == {}
    assert storage.write_root(data_root) == normal
    assert storage.find(data_root, "me-x-1") == normal / "me-x-1"
    s = storage.status(data_root)
    assert s["chosen"] is None and s["reachable"] and s["active"] == str(normal)
    assert not (
        data_root / "premium" / "storage.json"
    ).exists()  # nothing written just by looking


def test_chosen_folder_gets_new_recordings_and_old_ones_stay_found(data_root, usb):
    normal = data_root / "premium" / "datasets"
    old = _recording(normal, "me-old-20261201-100000")
    s = storage.choose(data_root, str(usb))
    assert s["chosen"] == str(usb) and s["reachable"] and s["free_gb"] > 0
    assert storage.write_root(data_root) == usb / "datasets"
    assert storage.read_roots(data_root) == [normal, usb / "datasets"]
    assert storage.find(data_root, old.name) == old  # still where it was
    assert old.is_dir() and (old / "manifest.json").is_file()  # nothing moved
    assert storage.find(data_root, "me-new-1") == usb / "datasets" / "me-new-1"
    new = _recording(usb / "datasets", "me-new-1")
    assert storage.find(data_root, "me-new-1") == new
    assert storage.choose(data_root, None)["chosen"] is None  # back to default
    assert storage.write_root(data_root) == normal and new.is_dir()  # nothing deleted


def test_unplugged_drive_falls_back_to_the_normal_folder(data_root, usb):
    storage.choose(data_root, str(usb))
    gone = usb.parent.parent / "usb-unplugged"
    os.replace(str(usb.parent), str(gone))  # the USB drive is gone
    assert storage.write_root(data_root) == data_root / "premium" / "datasets"
    assert not usb.exists()  # never re-created on another drive
    s = storage.status(data_root)
    assert (
        s["chosen"] == str(usb)
        and not s["reachable"]
        and "can't be reached" in s["note"]
    )
    assert (
        storage.read_roots(data_root) == []
    )  # nothing exists yet: callers handle that


@pytest.mark.parametrize("bad", ["relative/folder", "", None, 5])
def test_refuses_paths_that_are_not_full_folders(data_root, bad):
    with pytest.raises(storage.StorageError):
        storage.validate(data_root, bad)
    assert storage.load(data_root) == {}


def test_refuses_the_normal_folder_itself_and_inside_it(data_root):
    normal = data_root / "premium" / "datasets"
    for p in (normal, normal / "sub", data_root / "premium"):
        with pytest.raises(storage.StorageError, match="normal recordings folder"):
            storage.choose(data_root, str(p))
    assert storage.load(data_root) == {}


def test_refuses_a_file_a_system_folder_and_a_full_drive(
    data_root, tmp_path, monkeypatch
):
    f = tmp_path / "a-file"
    f.write_text("x")
    with pytest.raises(storage.StorageError):
        storage.choose(data_root, str(f))
    sys_dir = (
        (os.environ.get("SystemRoot") or r"C:\Windows") if os.name == "nt" else "/etc"
    )
    with pytest.raises(storage.StorageError, match="system folder"):
        storage.validate(data_root, os.path.join(sys_dir, "botmmo"))
    monkeypatch.setattr(storage, "_free_gb", lambda p: 0.5)
    with pytest.raises(storage.StorageError, match="Not enough space: only 0.5 GB"):
        storage.validate(data_root, str(tmp_path / "small"))


def test_refuses_a_folder_that_cant_be_written(data_root, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_can_write", lambda folder: False)
    with pytest.raises(storage.StorageError, match="can't save files"):
        storage.choose(data_root, str(tmp_path / "locked"))
    assert storage.load(data_root) == {}


def test_bad_ids_are_left_to_the_callers_own_check(data_root, usb):
    storage.choose(data_root, str(usb))
    assert (
        storage.find(data_root, "../x") == data_root / "premium" / "datasets" / "../x"
    )


def test_drives_lists_names_and_space_only():
    ds = storage.drives()
    assert isinstance(ds, list)
    for d in ds:
        assert set(d) == {"path", "label", "kind", "free_gb", "total_gb"}
        assert d["kind"] in {"usb", "fixed", "removable", "network", "unknown"}


# ---- the app uses it: library, "I'm the teacher" recorder, MMORPG plan, labeling
def test_library_lists_old_and_new_recordings_and_deletes_in_the_right_place(
    data_root, usb
):
    from bot_mmorpg.plugins.gameplay import teach_library as lib

    normal = data_root / "premium" / "datasets"
    _recording(normal, "me-my-game-20261201-100000", created=1.0)
    storage.choose(data_root, str(usb))
    new = _recording(usb / "datasets", "me-my-game-20261228-100000", created=2.0)
    ids = [r["id"] for r in lib.recordings(data_root)]
    assert ids == ["me-my-game-20261228-100000", "me-my-game-20261201-100000"]
    assert lib.same_game(data_root, new.name) == []  # one AI learns from one folder
    lib.delete(data_root, "recording", new.name)  # the player's own delete button
    assert not new.exists() and (normal / "me-my-game-20261201-100000").is_dir()


def test_im_the_teacher_saves_on_the_chosen_drive(data_root, usb):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.gameplay import teach_play as tp

    storage.choose(data_root, str(usb))

    class Screen:
        rng = np.random.default_rng(1)

        def read(self):
            return SimpleNamespace(image=self.rng.integers(0, 255, (270, 480, 3), dtype=np.uint8))  # fmt: skip

        def close(self):
            pass

    seq = [["W"], ["W", "A"], ["W", "D"], [], ["S"], [" "], ["A"], ["D"]]
    i = {"n": 0, "t": 0.0}

    def keys():
        i["n"] += 1
        return seq[i["n"] % len(seq)]

    def clock():
        i["t"] += 0.05
        return i["t"]

    t = tp.TeachPlay(data_root, key_check=keys, me_source_factory=Screen, countdown_s=0.0,
                     me_clock=clock, me_sleep=lambda s: None)  # fmt: skip
    t.start_record_me("My Racing Game", seconds=30)
    for _ in range(400):
        if not t.busy():
            break
        time.sleep(0.05)
    st = t.status()
    assert st["phase"] == "recorded", st
    assert ds.inspect_dataset(usb / "datasets", st["dataset_id"])["ok"]
    assert not (data_root / "premium" / "datasets" / st["dataset_id"]).exists()


def test_labeling_routes_and_storage_routes(data_root, usb):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    app = FastAPI()
    app.include_router(make_router(expected_token="tok", data_root=data_root))
    c = TestClient(app)
    h = {"X-Auth-Token": "tok"}
    assert c.get("/premium/storage").status_code == 401
    r = c.get("/premium/storage", headers=h).json()
    assert r["chosen"] is None and isinstance(r["drives"], list)
    bad = c.post("/premium/storage", json={"recordings_dir": "not/full"}, headers=h)
    assert bad.status_code == 400 and "full folder path" in bad.json()["detail"]
    ok = c.post("/premium/storage", json={"recordings_dir": str(usb)}, headers=h).json()
    assert ok["chosen"] == str(usb) and ok["active"] == str(usb / "datasets")
    assert c.get("/premium/label/datasets", headers=h).json() == {"datasets": []}
    back = c.post("/premium/storage", json={"recordings_dir": None}, headers=h).json()
    assert back["chosen"] is None
    assert c.post("/premium/storage", json={}, headers=h).json()["chosen"] is None


def test_labeling_lists_datasets_from_both_folders(data_root, usb, monkeypatch):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training import api as api_mod
    from bot_mmorpg.plugins.ai_training import labeling

    seen = []

    def fake(root):
        seen.append(Path(root))
        return [{"dataset_id": "same"}, {"dataset_id": Path(root).parent.name}]

    monkeypatch.setattr(labeling, "list_labeling_datasets", fake)
    (data_root / "premium" / "datasets").mkdir(parents=True)
    storage.choose(data_root, str(usb))
    app = FastAPI()
    app.include_router(api_mod.make_router(expected_token="tok", data_root=data_root))
    r = TestClient(app).get("/premium/label/datasets", headers={"X-Auth-Token": "tok"})
    assert seen == [data_root / "premium" / "datasets", usb / "datasets"]
    assert [d["dataset_id"] for d in r.json()["datasets"]] == [
        "same",
        "premium",
        "botmmo-recordings",
    ]


def test_rust_allowlist_and_settings_ui_are_wired():
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert '("GET", ["storage"]) | ("POST", ["storage"]) => true,' in rust
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    assert (
        'data-settings-tab="storage"' in html and 'data-settings-pane="storage"' in html
    )
    assert '<script src="./js/storage-settings.js"></script>' in html
    assert "window.storageSettings.open()" in html
    js = (ROOT / "tauri-ui" / "js" / "storage-settings.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "/premium/storage" in js
