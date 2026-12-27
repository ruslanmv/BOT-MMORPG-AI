"""Read the missions in the app: watches only, stays on this PC, and tells the player plainly what is wrong."""

import json
import threading
import time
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
    w = live.MissionWatch(tmp_path, screens, lambda root: lambda img: goal, every=0.0)
    w.start("My game")
    assert until(lambda: w.status().get("objective"))
    s = w.stop()
    assert s["objective"] == "Raggiungi il molo" and s["mission"] == "Vecchi amici"
    assert s["said"] == ["Muoviti!"] and s["state"] == "stopped" and not w.busy()
    assert not [f for f in tmp_path.rglob("*") if f.suffix in (".jpg", ".png")]


def test_black_card_and_dead_ai_are_explained(tmp_path):
    w = live.MissionWatch(tmp_path, lambda s, t: (lambda: (None, live.CARD), lambda: None), lambda r: lambda i: None)  # fmt: skip
    w.start("My game")
    assert until(lambda: w.status()["state"] == "paused") and "HDCP" in w.status()["why"]  # fmt: skip
    w.stop()

    def dead(img):
        raise ConnectionRefusedError("refused")

    w = live.MissionWatch(tmp_path, screens, lambda r: dead, every=0.0)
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
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            said = {"objective": "Find the key", "says": [], "scene": "playing"}
            out = {"model": body["model"], "choices": [{"message": {"role": "assistant", "content": json.dumps(said)}}]}  # fmt: skip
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
    finally:
        w.stop()
        server.shutdown()
    assert seen[0]["model"] == "my-vision-model" and "image_url" in json.dumps(seen[0])


def test_never_leaves_this_pc(tmp_path, monkeypatch):
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_LOCAL_URL", "https://example.com/v1")
    teacher.save_prefs(tmp_path, "none", "my-vision-model", "")
    with pytest.raises(Exception, match="loopback"):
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
