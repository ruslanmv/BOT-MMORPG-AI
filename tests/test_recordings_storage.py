"""Premium recordings on the drive picked in Settings -> Recordings. Additive only: moves nothing."""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training import storage
from bot_mmorpg.plugins.platform_bridge import record_drive as rd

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
def usb(tmp_path, monkeypatch):
    """A pretend USB drive; ``pick`` chooses it as the Settings page does."""
    drive = tmp_path / "usb"
    drive.mkdir()
    find = lambda: [{"id": "F:", "path": str(p), "label": "USB"} for p in tmp_path.glob("usb*")]  # noqa: E731  # fmt: skip
    monkeypatch.setattr(rd, "_windows_drives", find)
    monkeypatch.setattr(rd, "_other_drives", find)
    monkeypatch.setattr(rd, "MIN_FREE", 1)
    return drive


def pick(data_root, usb):
    assert rd.select(data_root, "F:")["on_drive"]
    return usb / rd.FOLDER / storage.ON_DRIVE


def test_nothing_chosen_keeps_the_normal_folder(data_root):
    normal = data_root / "premium" / "datasets"
    assert storage.write_root(data_root) == normal
    assert storage.find(data_root, "me-x-1") == normal / "me-x-1"
    assert storage.read_roots(data_root) == []
    assert not (data_root / "premium").exists()  # nothing written just by looking


def test_the_drive_gets_new_recordings_and_old_ones_stay_found(data_root, usb):
    normal = data_root / "premium" / "datasets"
    old = _recording(normal, "me-old-20261201-100000")
    there = pick(data_root, usb)
    assert storage.write_root(data_root) == there
    assert storage.find(data_root, old.name) == old and old.is_dir()
    new = _recording(there, "me-new-1")
    assert storage.read_roots(data_root) == [normal, there]
    assert storage.find(data_root, "me-new-1") == new
    rd.select(data_root, None)  # back to this PC: the drive's recordings stay listed
    assert storage.write_root(data_root) == normal
    assert storage.find(data_root, "me-new-1") == new


def test_an_unplugged_drive_means_the_normal_folder(data_root, usb):
    _recording(pick(data_root, usb), "me-new-1")
    usb.rename(usb.parent / "away")
    assert storage.write_root(data_root) == data_root / "premium" / "datasets"
    assert storage.read_roots(data_root) == [] and not usb.exists()
    (usb.parent / "away").rename(usb.parent / "usb-other-letter")
    assert storage.find(data_root, "me-new-1").is_dir()


def test_bad_ids_are_left_to_the_callers_own_check(data_root, usb):
    pick(data_root, usb)
    normal = data_root / "premium" / "datasets"
    assert storage.find(data_root, "../x") == normal / "../x"


def test_library_lists_old_and_new_recordings_and_deletes_in_the_right_place(
    data_root, usb
):
    from bot_mmorpg.plugins.gameplay import teach_library as lib

    normal = data_root / "premium" / "datasets"
    _recording(normal, "me-my-game-20261201-100000", created=1.0)
    there = pick(data_root, usb)
    new = _recording(there, "me-my-game-20261228-100000", created=2.0)
    ids = [r["id"] for r in lib.recordings(data_root)]
    assert ids == ["me-my-game-20261228-100000", "me-my-game-20261201-100000"]
    assert lib.same_game(data_root, new.name) == []  # one AI learns from one folder
    lib.delete(data_root, "recording", new.name)  # the player's own delete button
    assert not new.exists() and (normal / "me-my-game-20261201-100000").is_dir()


def test_im_the_teacher_saves_on_the_chosen_drive(data_root, usb):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.gameplay import teach_play as tp

    there = pick(data_root, usb)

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
    assert ds.inspect_dataset(there, st["dataset_id"])["ok"]
    assert not (data_root / "premium" / "datasets" / st["dataset_id"]).exists()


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
    there = pick(data_root, usb)
    there.mkdir()
    app = FastAPI()
    app.include_router(api_mod.make_router(expected_token="tok", data_root=data_root))
    r = TestClient(app).get("/premium/label/datasets", headers={"X-Auth-Token": "tok"})
    assert seen == [data_root / "premium" / "datasets", there]
    assert [d["dataset_id"] for d in r.json()["datasets"]] == [
        "same",
        "premium",
        rd.FOLDER,
    ]


def test_one_setting_one_page_one_route():
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    assert html.count('data-settings-tab="recordings"') == 1
    assert 'data-settings-tab="storage"' not in html
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert '["recordings", "drive"]' in rust and '["storage"]' not in rust
