"""The Claude Code developer connector (devtools/claude_connector) speaks MCP
over stdio and keeps to its limits. No network: OllaBridge tools are not
called here."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SERVER = REPO / "devtools" / "claude_connector" / "server.py"


class Conn:
    def __init__(self, env_extra=None):
        import os

        env = dict(os.environ)
        env["BOTMMO_PYTHON"] = sys.executable
        env.pop("BOTMMO_SIDECAR_URL", None)
        env.update(env_extra or {})
        self.p = subprocess.Popen(
            [sys.executable, str(SERVER)],
            cwd=REPO,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.n = 0

    def send(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        if notify:
            return None
        return json.loads(self.p.stdout.readline())

    def call(self, name, args=None):
        r = self.send("tools/call", {"name": name, "arguments": args or {}})
        res = r["result"]
        return res["isError"], res["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)


@pytest.fixture
def conn():
    c = Conn()
    r = c.send(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    )
    assert r["result"]["serverInfo"]["name"] == "bot-mmorpg-dev"
    assert r["result"]["protocolVersion"] == "2025-06-18"
    c.send("notifications/initialized", notify=True)
    yield c
    c.close()


def test_lists_tools_with_schemas(conn):
    tools = {t["name"]: t for t in conn.send("tools/list")["result"]["tools"]}
    for name in (
        "project_map",
        "environment_check",
        "run_tests",
        "lint",
        "sidecar_start",
        "sidecar_status",
        "recent_errors",
        "premium_jobs",
        "premium_job",
        "premium_policy",
        "premium_demo",
        "modelhub_models",
        "ollabridge_models",
        "ollabridge_preflight",
    ):
        assert name in tools
        assert tools[name]["inputSchema"]["type"] == "object"


def test_unknown_method_and_tool(conn):
    assert conn.send("does/not/exist")["error"]["code"] == -32601
    assert conn.send("tools/call", {"name": "nope"})["error"]["code"] == -32602
    assert conn.send("ping")["result"] == {}


def test_project_map_and_policy(conn):
    err, text = conn.call("project_map")
    assert not err and "modelhub/tauri.py" in text
    err, text = conn.call(
        "premium_policy",
        {
            "game_id": "gta_vi",
            "platform_id": "steam_pc",
            "connector_id": "steam_pc_window",
            "mode": "visual_only",
        },
    )
    assert not err and json.loads(text)["allowed"] is False


def test_jobs_read_from_a_data_root(conn, tmp_path):
    root = REPO / ".dev-data" / "pytest-connector"
    jobs = root / "premium" / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    rec = {
        "job_id": "job_abc123",
        "plan": {"game_id": "autoteach_courier", "mode": "visual_only"},
        "state": "failed",
        "reason": "boom",
        "created_at": 1.0,
        "artifacts": {"error_trace": "Traceback ..."},
    }
    (jobs / "job_abc123.json").write_text(json.dumps(rec))
    try:
        err, text = conn.call("premium_jobs", {"data_root": str(root)})
        listed = json.loads(text)["jobs"]
        assert not err and listed[0]["job_id"] == "job_abc123"
        assert listed[0]["has_error_trace"]
        err, text = conn.call(
            "premium_job", {"job_id": "job_abc123", "data_root": str(root)}
        )
        assert not err and json.loads(text)["reason"] == "boom"
    finally:
        import shutil

        shutil.rmtree(root, ignore_errors=True)


def test_refuses_paths_outside_repo_and_bad_ids(conn, tmp_path):
    err, text = conn.call("premium_jobs", {"data_root": "/etc"})
    assert err and "outside" in text
    err, text = conn.call("run_tests", {"target": "../../etc/passwd"})
    assert err and "outside" in text
    err, text = conn.call("premium_job", {"job_id": "../../secrets"})
    assert err


def test_sidecar_request_needs_a_sidecar_and_refuses_remote(conn):
    err, text = conn.call("sidecar_request", {"method": "GET", "path": "/health"})
    assert err and "no sidecar" in text
    remote = Conn({"BOTMMO_SIDECAR_URL": "http://example.com:80"})
    try:
        remote.send("initialize", {"protocolVersion": "2025-06-18"})
        err, text = remote.call("sidecar_request", {"method": "GET", "path": "/health"})
        assert err and "no sidecar" in text  # non-loopback URL was ignored
    finally:
        remote.close()


def test_sidecar_lifecycle(conn):
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    err, text = conn.call("sidecar_start", {"timeout_s": 120})
    assert not err, text
    try:
        err, text = conn.call("sidecar_status")
        status = json.loads(text)
        assert status["/health"]["status"] == 200
        assert status["/premium/status"]["status"] == 200
        err, text = conn.call(
            "sidecar_request", {"method": "GET", "path": "/premium/catalog"}
        )
        assert json.loads(text)["status"] == 200
    finally:
        err, text = conn.call("sidecar_stop")
        assert json.loads(text)["stopped"] is True
