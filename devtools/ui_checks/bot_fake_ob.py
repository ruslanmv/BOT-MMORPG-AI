"""Stand-in OllaBridge for the BOT-MMORPG-AI Premium UI test, then the real sidecar."""

import json, sys, threading, runpy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

state = {"approved": False}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _j(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/device/start":
            return self._j(
                200,
                {
                    "user_code": "BOTM-2026",
                    "device_code": "dc-secret",
                    "verification_url": "http://127.0.0.1:9098/link",
                    "expires_in": 600,
                },
            )
        if self.path == "/device/poll":
            return self._j(
                200,
                {
                    "status": "approved",
                    "device_id": "dev_botmmo",
                    "device_token": "tok-fake",
                }
                if state["approved"]
                else {"status": "pending"},
            )
        self._j(404, {})

    def do_GET(self):
        if self.path.startswith("/link"):
            state["approved"] = True
            return self._j(200, {"approved": True})
        if self.path == "/v1/models":
            ok = self.headers.get("Authorization") == "Bearer tok-fake"
            return self._j(
                200 if ok else 401,
                {
                    "data": [
                        {"id": "homepilot-vision", "display_name": "HomePilot Vision"},
                        {"id": "free-fast", "display_name": "Free Fast"},
                        {"id": "free-best", "display_name": "Free Best"},
                    ]
                },
            )
        self._j(404, {})


threading.Thread(
    target=ThreadingHTTPServer(("127.0.0.1", 9098), H).serve_forever, daemon=True
).start()
sys.path[:0] = ["./src", "."]  # run from the repository root
from bot_mmorpg.plugins.ai_training import account

account.OLLABRIDGE_URL = "http://127.0.0.1:9098"
account.CLOUD_API = "http://127.0.0.1:9098/v1"
sys.argv = [
    "modelhub.tauri",
    "--port",
    "8792",
    "--token",
    "T",
    "--data-root",
    sys.argv[1],
]
runpy.run_module("modelhub.tauri", run_name="__main__")
