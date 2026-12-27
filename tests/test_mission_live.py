"""Read the missions in the app: watches only, stays on this PC, and tells the player plainly what is wrong."""

import json
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bot_mmorpg.plugins.ai_training import teacher
from bot_mmorpg.plugins.mission import live
from bot_mmorpg.plugins.mission.api import make_mission_router
from bot_mmorpg.plugins.mission.reader import Reading

ROOT = Path(__file__).resolve().parents[1]
RNG = np.random.default_rng(1)
SCENES = [RNG.integers(0, 255, (360, 640, 3), np.uint8) for _ in range(6)]


def until(test, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


def screens(sel=None, window=""):
    n = [0]

    def look():
        time.sleep(0.01)
        n[0] += 1
        return SCENES[(n[0] // 8) % len(SCENES)], ""

    return look, lambda: None


def test_goal_and_words_reach_the_screen_and_it_stops(tmp_path):
    goal = Reading("Raggiungi il molo", "Vecchi amici", ["Muoviti!"], "X", "playing")
    w = live.MissionWatch(
        tmp_path, screens, lambda root, online: lambda img: goal, every=0.0
    )
    w.start("My game")
    assert until(lambda: w.status().get("objective"))
    s = w.stop()
    assert s["objective"] == "Raggiungi il molo" and s["mission"] == "Vecchi amici"
    assert s["said"] == ["Muoviti!"] and s["state"] == "stopped" and not w.busy()
    assert not [f for f in tmp_path.rglob("*") if f.suffix in (".jpg", ".png")]


def test_black_card_and_dead_ai_are_explained(tmp_path):
    w = live.MissionWatch(tmp_path, lambda s, t: (lambda: (None, live.CARD), lambda: None), lambda r, o: lambda i: None)  # fmt: skip
    w.start("My game")
    assert until(lambda: w.status()["state"] == "paused") and "HDCP" in w.status()["why"]  # fmt: skip
    w.stop()

    def dead(img):
        raise ConnectionRefusedError("refused")

    w = live.MissionWatch(tmp_path, screens, lambda r, o: dead, every=0.0)
    w.start("My game")
    assert until(lambda: w.status()["state"] == "error")
    assert "OllaBridge Local" in w.status()["why"]


def test_it_needs_a_window_and_a_local_model(tmp_path):
    with pytest.raises(ValueError, match="window"):
        live.MissionWatch(tmp_path, screens).start("")
    with pytest.raises(ValueError, match="AI Teacher"):
        live.MissionWatch(tmp_path, screens).start("My game")


def test_real_http_to_a_pretend_local_ai(tmp_path, monkeypatch):
    seen = []

    class AI(BaseHTTPRequestHandler):
        def do_GET(self):
            models = [{"id": "my-vision-model", "source": "ollama"}, {"id": "net-model", "source": "byok:cloud"}]  # fmt: skip
            self.answer({"data": models})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            said = {"objective": "Find the key", "says": [], "scene": "playing"}
            out = {"model": body["model"], "choices": [{"message": {"role": "assistant", "content": json.dumps(said)}}]}  # fmt: skip
            self.answer(out)

        def answer(self, out):
            raw = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), AI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_LOCAL_URL", f"http://127.0.0.1:{server.server_port}/v1")  # fmt: skip
    teacher.save_prefs(tmp_path, "none", "my-vision-model", "")
    w = live.MissionWatch(tmp_path, screens, every=0.0)
    try:
        w.start("My game")
        assert until(lambda: w.status().get("objective") == "Find the key"), w.status()
        assert w.stop()["online"] is False
        # an online model behind the same local gateway: no picture leaves before the player says yes
        teacher.save_prefs(tmp_path, "none", "net-model", "")
        n = len(seen)
        with pytest.raises(live.OnlineModel, match="runs on the internet"):
            w.start("My game")
        assert len(seen) == n and not w.busy()
        assert w.start("My game", online=True)["online"] is True
        assert until(lambda: len(seen) > n)
        w.stop()
        with pytest.raises(live.OnlineModel):  # the yes was for one session
            w.start("My game")
        teacher.save_prefs(tmp_path, "none", "gone-model", "")
        with pytest.raises(ValueError, match="not in OllaBridge's list"):
            w.start("My game")
    finally:
        w.stop()
        server.shutdown()
    assert seen[0]["model"] == "my-vision-model" and "image_url" in json.dumps(seen[0])


def test_never_leaves_this_pc(tmp_path, monkeypatch):
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_LOCAL_URL", "https://example.com/v1")
    teacher.save_prefs(tmp_path, "none", "my-vision-model", "")
    with pytest.raises(Exception, match="on this PC"):
        live.MissionWatch(tmp_path, screens).start("My game")


def test_routes_need_the_token_and_are_allowed_by_the_app(tmp_path):
    app = FastAPI()
    app.include_router(make_mission_router(expected_token="t", watch=live.MissionWatch(tmp_path)), prefix="/premium")  # fmt: skip
    c = TestClient(app)
    assert c.get("/premium/mission/status").status_code == 401
    h = {"x-auth-token": "t"}
    assert c.get("/premium/mission/status", headers=h).json()["state"] == "idle"
    assert c.post("/premium/mission/start", headers=h, json={}).status_code == 422
    rust = (ROOT / "src-tauri/src/main.rs").read_text(encoding="utf-8")
    assert '("POST", ["mission", "start"])' in rust


def test_it_never_presses_anything():
    for f in ("live", "reader", "api"):
        src = (ROOT / f"src/bot_mmorpg/plugins/mission/{f}.py").read_text(encoding="utf-8")  # fmt: skip
        assert not any(x in src for x in ("run_mine", "inputs", "KeySender", "directkeys"))  # fmt: skip


def test_only_a_card_picture_can_be_sent_and_only_to_a_private_place(tmp_path, monkeypatch):  # fmt: skip
    import importlib.util

    from PIL import Image

    spec = importlib.util.spec_from_file_location("card_picture", ROOT / "devtools/windows_pc/card_picture.py")  # fmt: skip
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    monkeypatch.setattr(cp, "SHOTS", tmp_path)
    sent = []
    api = types.SimpleNamespace(repo_info=lambda *a, **k: types.SimpleNamespace(private=private[0]),
                                upload_file=lambda **k: sent.append(k))  # fmt: skip
    private = [False]
    shot, other = tmp_path / "card-20261227-101500-001.png", tmp_path / "bank.png"
    for f in (shot, other):
        Image.new("RGB", (1920, 1080), (9, 90, 200)).save(f)
    for bad in (str(other), str(shot)):  # another file; then a dataset that is public
        with pytest.raises(SystemExit):
            cp.send(bad, api)
    assert not sent
    private[0] = True
    assert cp.send(str(shot), api)["private"] and sent[0]["path_in_repo"].endswith(".jpg")  # fmt: skip


def test_reads_elgatos_own_window_when_that_app_holds_the_card(monkeypatch):
    from bot_mmorpg.plugins.platform_bridge.frame_source import CaptureError

    def busy(sel):
        raise CaptureError("could not open video device 1")

    asked, seen = [], [np.zeros((1000, 1600, 3), np.uint8), None]
    monkeypatch.setattr(live, "_card", busy)
    monkeypatch.setattr(live, "_window", lambda t: asked.append(t) or (lambda: (seen.pop(0), "other window"), lambda: None))  # fmt: skip
    look, _ = live._console({"kind": "uvc", "device_index": 1})
    assert look()[0].shape == (880, 1600, 3) and asked == ["4K Capture Utility"]
    assert look() == (None, live.ELGATO_WAIT)


def test_nothing_is_sent_after_stop_and_a_slow_old_answer_is_thrown_away(tmp_path):
    """Found by the CI, 2026-12-27: one more picture could leave just after Stop."""
    sent, sent_by = [], []
    inside, let_go, hold = threading.Event(), threading.Event(), threading.Event()

    def reader(root, online):
        me = len(sent_by)
        sent_by.append(me)

        def read(img):
            sent.append(me)
            if me == 0:
                inside.set()
                let_go.wait(20)
                return Reading("OLD", None, [], None, "playing")
            hold.wait(20)  # the new session has no answer of its own yet
            return None

        return read

    w = live.MissionWatch(tmp_path, screens, reader, every=0.0)
    w.start("My game")
    assert inside.wait(5)
    time.sleep(0.4)  # newer pictures are waiting now
    w.stop()  # the first answer is still on its way
    assert sent == [0] and not w.busy()
    w.start("My game")
    let_go.set()
    assert until(lambda: 1 in sent)
    time.sleep(0.5)
    assert sent.count(0) == 1  # the old reader never sends again
    assert w.status()["objective"] is None  # and its late answer is not shown
    hold.set()
    w.stop()
    n = len(sent)
    time.sleep(0.4)
    assert len(sent) == n
