"""Settings -> Capture card: list, choose, test (no real hardware: fakes only)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

from bot_mmorpg.plugins.platform_bridge import capture_devices as cd
from bot_mmorpg.plugins.platform_bridge import frame_source as fs


class FakeCap:
    def set(self, *a):
        return True

    def __init__(self, frame, opened=True):
        self.frame, self.opened = frame, opened

    def isOpened(self):
        return self.opened

    def read(self):
        return True, self.frame

    def release(self):
        pass


@pytest.fixture(autouse=True)
def _lock_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMECAPTURE_LOCK_DIR", str(tmp_path / "locks"))


def test_capture_cards_are_ranked_first_and_keep_their_device_numbers():
    names = [
        "Integrated Webcam",
        "USB Video",
        "OBS Virtual Camera",
        "Game Capture HD60 X",
    ]
    devs = cd.list_video_devices(names=lambda: names)
    assert [d["name"] for d in devs[:2]] == ["Game Capture HD60 X", "USB Video"]
    assert devs[0]["index"] == 3 and devs[0]["likely_capture_card"]
    assert next(d for d in devs if d["name"] == "OBS Virtual Camera")[
        "obs_virtual_camera"
    ]
    assert cd.capture_card_rank("AVerMedia Live Gamer ULTRA") == 2
    assert cd.capture_card_rank("Integrated Webcam") == 0
    assert len(cd.list_video_devices(names=lambda: [])) == 4  # numbered fallback


def test_selection_is_saved_validated_and_defaults_to_the_screen(tmp_path):
    assert cd.load_selection(tmp_path) == {"kind": "screen"}
    rec = cd.save_selection(tmp_path, "uvc", 3, "Game Capture HD60 X")
    assert (
        cd.load_selection(tmp_path)["device_index"] == 3
        and rec["name"] == "Game Capture HD60 X"
    )
    for bad in (("uvc", None), ("uvc", -1), ("uvc", 999), ("hdmi", 1)):
        with pytest.raises(ValueError):
            cd.save_selection(tmp_path, *bad)
    (tmp_path / "premium" / "capture.json").write_text(
        '{"kind": "uvc", "device_index": "x"}'
    )
    assert cd.load_selection(tmp_path) == {"kind": "screen"}  # corrupt -> safe default


def test_device_test_reports_a_good_picture_and_releases_the_card():
    good = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), dtype=np.uint8)

    def make(i):
        return fs.UVCCaptureSource(
            i, owner="settings test", opener=lambda _i: FakeCap(good)
        )

    r = cd.test_device(2, frames=10, source_factory=make)
    assert r["ok"] and (r["width"], r["height"]) == (1280, 720) and r["frames"] == 10
    again = cd.test_device(
        2, frames=3, source_factory=make
    )  # lock released: can test again
    assert again["frames"] == 3


def test_device_test_explains_black_busy_and_unopenable_cards():
    black = np.zeros((480, 640, 3), np.uint8)

    def make(i):
        return fs.UVCCaptureSource(i, opener=lambda _i: FakeCap(black))

    r = cd.test_device(1, frames=10, source_factory=make)
    assert not r["ok"] and any("HDCP" in t for t in r["tips"])
    holder = fs.UVCCaptureSource(5, owner="GamePilot", opener=lambda _i: FakeCap(black))
    holder.open()
    try:
        busy = cd.test_device(
            5,
            frames=3,
            source_factory=lambda i: fs.UVCCaptureSource(
                i, opener=lambda _i: FakeCap(black)
            ),
        )
        assert not busy["ok"] and any("in use" in t for t in busy["tips"])
    finally:
        holder.close()
    dead = cd.test_device(
        7,
        frames=3,
        source_factory=lambda i: fs.UVCCaptureSource(
            i, opener=lambda _i: FakeCap(black, opened=False)
        ),
    )
    assert not dead["ok"] and dead["error"] and any("USB" in t for t in dead["tips"])


def test_windows_opens_with_directshow_first_so_numbers_match_the_names(monkeypatch):
    import types

    calls = []

    def video_capture(index, backend=None):
        calls.append(backend)
        return FakeCap(None, opened=(backend == "MSMF"))

    fake_cv2 = types.SimpleNamespace(
        CAP_DSHOW="DSHOW",
        CAP_MSMF="MSMF",
        VideoCapture=video_capture,
        CAP_PROP_FRAME_WIDTH="w",
        CAP_PROP_FRAME_HEIGHT="h",
    )
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)
    monkeypatch.setattr(fs.sys, "platform", "win32")
    cap = fs._default_opener(0)
    assert calls == ["DSHOW", "MSMF"] and cap.isOpened()


def test_the_card_is_found_by_name_and_never_the_webcam():
    pc = lambda: ["Integrated Webcam", "Game Capture HD60 X"]  # noqa: E731
    assert cd.find_card(names=pc) == {"index": 1, "name": "Game Capture HD60 X"}
    moved = {"kind": "uvc", "device_index": 0, "name": "Game Capture HD60 X"}
    assert cd.find_card(moved, pc)["index"] == 1  # its number changed
    with pytest.raises(ValueError, match="not plugged in"):
        cd.find_card(moved, lambda: ["Integrated Webcam"])
    with pytest.raises(ValueError, match="No capture card"):
        cd.find_card(names=lambda: ["Integrated Webcam", "OBS Virtual Camera"])


def test_a_busy_card_is_never_swapped_for_another_device_and_opens_in_full_hd(monkeypatch):  # fmt: skip
    import types

    calls, size = [], {}

    class Cap(FakeCap):
        def set(self, k, v):
            size[k] = v

    def video_capture(index, backend=None):
        calls.append(backend)
        return Cap(None, opened=free[0])

    free = [False]
    fake = types.SimpleNamespace(CAP_DSHOW="DSHOW", CAP_MSMF="MSMF", CAP_PROP_FRAME_WIDTH="w",
                                 CAP_PROP_FRAME_HEIGHT="h", VideoCapture=video_capture)  # fmt: skip
    monkeypatch.setitem(sys.modules, "cv2", fake)
    monkeypatch.setattr(fs.sys, "platform", "win32")
    monkeypatch.setattr(cd, "device_names", lambda: ["Webcam", "Game Capture HD60 X"])
    assert fs._default_opener(1) is None and calls == ["DSHOW"]
    free[0] = True
    assert fs._default_opener(0) is not None and size == {}  # a webcam is left alone
    assert fs._default_opener(1) is not None and size == {"w": 1920, "h": 1080}


def test_screenshot_is_saved_full_size_and_black_is_explained(tmp_path):
    good = np.random.default_rng(1).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)
    for picture, black in ((good, False), (np.zeros_like(good), True)):
        r = cd.screenshot(3, tmp_path, lambda i: fs.UVCCaptureSource(i, opener=lambda _i: FakeCap(picture)))  # fmt: skip
        assert (r["width"], r["height"], r["black"]) == (1920, 1080, black)
        assert Path(r["file"]).is_file() and bool(r["tips"]) == black
        assert r["picture"].startswith("data:image/jpeg;base64,")


def test_the_installed_app_brings_what_reads_the_names():
    root = Path(__file__).resolve().parents[1]
    deps = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert (
        "pygrabber"
        in deps.split("dependencies = [")[1].split("project.optional-dependencies")[0]
    )
    assert "pygrabber" in (root / "scripts/build_pipeline.ps1").read_text(encoding="utf-8")  # fmt: skip


def test_capture_routes(tmp_path):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    good = np.random.default_rng(1).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    app = FastAPI()
    app.include_router(
        make_router(
            expected_token="tok",
            data_root=tmp_path,
            capture_source_factory=lambda i: fs.UVCCaptureSource(
                i, opener=lambda _i: FakeCap(good)
            ),
        )
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "tok"}
    assert c.get("/premium/capture/devices").status_code == 401
    r = c.get("/premium/capture/devices", headers=h).json()
    assert len(r["devices"]) >= 1 and r["selected"] == {"kind": "screen"}
    assert (
        c.post(
            "/premium/capture/select",
            json={"kind": "uvc", "device_index": 2, "name": "Elgato"},
            headers=h,
        ).status_code
        == 200
    )
    assert c.get("/premium/capture/selected", headers=h).json()["device_index"] == 2
    assert (
        c.post("/premium/capture/select", json={"kind": "uvc"}, headers=h).status_code
        == 422
    )
    t = c.post("/premium/capture/test", json={"device_index": 2}, headers=h).json()
    assert t["width"] == 640 and t["frames"] > 0
    assert (
        c.post(
            "/premium/capture/test", json={"device_index": 99}, headers=h
        ).status_code
        == 422
    )
