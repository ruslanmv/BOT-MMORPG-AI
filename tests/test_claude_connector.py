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


# ---- voice tools against a fake loopback SonicAgent ---------------------------


def _fake_sonic(key):
    import io
    import threading
    import wave
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = {}

    def wav_bytes():
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\0\0" * 22050)
        return buf.getvalue()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", extra=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _authed(self):
            if self.headers.get("Authorization") != f"Bearer {key}":
                self._send(401, {"error": {"code": "unauthenticated", "message": "no"}})
                return False
            return True

        def do_GET(self):
            if self.path == "/health/ready":
                self._send(
                    200,
                    {
                        "status": "ready",
                        "stt": {
                            "ready": True,
                            "model": "whisper-tiny",
                            "languages": ["en"],
                        },
                        "tts": {"ready": True, "voices": ["en_US-lessac-medium"]},
                    },
                )
            elif self.path == "/v1/voices":
                self._send(
                    200,
                    {
                        "voices": [
                            {
                                "id": "en_US-lessac-medium",
                                "language": "en",
                                "gender": "female",
                            },
                            {
                                "id": "it_IT-paola-medium",
                                "language": "it",
                                "gender": "female",
                            },
                        ]
                    },
                )
            elif self.path == "/v1/audio/capabilities" and self._authed():
                self._send(200, {"version": 1})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if not self._authed():
                return
            if self.path == "/v1/audio/speech":
                seen["speech"] = json.loads(body)
                self._send(
                    200,
                    wav_bytes(),
                    "audio/wav",
                    {"X-Sonic-Voice": "en_US-lessac-medium"},
                )
            elif self.path == "/v1/audio/transcriptions":
                seen["upload"] = body
                self._send(
                    200,
                    {
                        "text": "Training finished. The new model passed evaluation.",
                        "language": "en",
                        "model": "whisper-tiny",
                        "is_final": True,
                        "request_id": "r1",
                        "duration_ms": 1000,
                    },
                )

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def test_voice_tools_round_trip_against_fake_service():
    key = "k" * 32
    srv, seen = _fake_sonic(key)
    c = Conn(
        {
            "BOTMMO_SONIC_URL": f"http://127.0.0.1:{srv.server_address[1]}",
            "BOTMMO_SONIC_API_KEY": key,
        }
    )
    try:
        c.send("initialize", {"protocolVersion": "2025-06-18"})
        err, text = c.call("voice_status")
        st = json.loads(text)
        assert not err and st["authenticated"] and st["ready"]["tts"]["voices"] == 1
        err, text = c.call("voice_list", {"language": "it"})
        assert [v["id"] for v in json.loads(text)["voices"]] == ["it_IT-paola-medium"]
        err, text = c.call("voice_roundtrip", {"language": "en"})
        rt = json.loads(text)
        assert not err and rt["word_error_rate"] == 0.0
        assert rt["speech"]["seconds"] == 1.0 and rt["speech"]["sample_rate"] == 22050
        assert seen["speech"]["text"].startswith("Training finished")
        assert b'name="file"' in seen["upload"] and b"RIFF" in seen["upload"]
        assert key not in text
        wav = Path(rt["speech"]["path"])
        assert wav.is_file() and (REPO / ".dev-data") in wav.parents
        wav.unlink()
        err, text = c.call("transcribe", {"path": "/etc/hostname"})
        assert err and "outside" in text
        err, text = c.call("speak", {"text": "x" * 2001})
        assert err
    finally:
        c.close()
        srv.shutdown()


def test_voice_wrong_key_and_remote_http_are_refused():
    srv, _ = _fake_sonic("k" * 32)
    c = Conn(
        {
            "BOTMMO_SONIC_URL": f"http://127.0.0.1:{srv.server_address[1]}",
            "BOTMMO_SONIC_API_KEY": "wrong-key-wrong-key-wrong",
        }
    )
    try:
        c.send("initialize", {"protocolVersion": "2025-06-18"})
        err, text = c.call("speak", {"text": "hello"})
        assert err and "401" in text and "BOTMMO_SONIC_API_KEY" in text
    finally:
        c.close()
        srv.shutdown()
    c = Conn({"BOTMMO_SONIC_URL": "http://example.com"})
    try:
        c.send("initialize", {"protocolVersion": "2025-06-18"})
        err, text = c.call("speak", {"text": "hello"})
        assert err and "https" in text
    finally:
        c.close()


def test_word_error_rate():
    sys.path.insert(0, str(SERVER.parent))
    try:
        import server as conn_server
    finally:
        sys.path.remove(str(SERVER.parent))
    wer = conn_server.word_error_rate
    assert wer("Hello, world.", "hello world") == 0.0
    assert wer("a b c d", "a x c") == 0.5


def test_sidecar_token_is_passed_as_one_argument():
    """A URL-safe random token can start with "-"; as a separate argument argparse
    reads it as a missing value (CI: "argument --token: expected one argument")."""
    import argparse
    from pathlib import Path

    src = (
        Path(__file__).resolve().parents[1]
        / "devtools"
        / "claude_connector"
        / "server.py"
    ).read_text(encoding="utf-8")
    assert (
        'f"--token={self.token}"' in src
        and '"--token",\n                    self.token' not in src
    )
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--token", type=str, default=""
    )  # as modelhub/tauri.py declares it
    with pytest.raises(SystemExit):
        parser.parse_args(["--token", "-abc123"])
    assert parser.parse_args(["--token=-abc123"]).token == "-abc123"


def _server_module():
    sys.path.insert(0, str(SERVER.parent))
    try:
        import server as conn_server
    finally:
        sys.path.remove(str(SERVER.parent))
    return conn_server


def test_sim_catalog_is_dev_only_and_lists_metadrive(conn):
    err, text = conn.call("sim_catalog")
    assert not err
    cat = json.loads(text)
    assert "never shipped" in cat["note"].lower()
    ids = {s["id"]: s for s in cat["simulators"]}
    assert (
        ids["metadrive"]["runnable_here"] is True
        and ids["metadrive"]["status"] == "verified"
    )
    for s in cat["simulators"]:
        assert s["license"] and s["install"] and isinstance(s["installed"], bool)


def test_sim_frames_needs_install_and_builds_a_headless_command(tmp_path, monkeypatch):
    srv = _server_module()
    monkeypatch.setattr(srv, "SIMS_DATA", tmp_path / "sims")
    with pytest.raises(srv.ToolError, match="not installed"):
        srv._sim_python("metadrive")
    with pytest.raises(srv.ToolError, match="no runner"):
        srv._sim_python("gta_v")
    assert srv._safe_name("../../etc x") == "etcx"
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(srv.shutil, "which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(
        srv, "_on_windows", lambda: False
    )  # not os.name: pathlib reads it
    cmd, env = srv.sim_command({"steps": 9, "every": 3}, Path("/py"), tmp_path / "out")
    assert cmd[:2] == ["xvfb-run", "-a"] and "--steps=9" in cmd and "--every=3" in cmd
    assert env == {"LIBGL_ALWAYS_SOFTWARE": "1"}
    monkeypatch.setenv("DISPLAY", ":0")
    cmd, env = srv.sim_command({}, Path("/py"), tmp_path / "out")
    assert cmd[0] == str(Path("/py")) and env is None  # "\\py" on Windows


def test_sim_files_are_not_shipped():
    """devtools/ (simulators included) must stay out of the wheel and the desktop bundle."""
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'packages = ["src/bot_mmorpg"]' in pyproject
    conf = json.loads(
        (REPO / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    resources = json.dumps(conf)
    assert "devtools" not in resources and "sim_games" not in resources


def test_model_factory_tools_are_listed(conn):
    tools = {t["name"]: t for t in conn.send("tools/list")["result"]["tools"]}
    for name in (
        "sim_frames",
        "sim_train",
        "sim_eval",
        "store_search",
        "model_publish",
        "model_approve",
    ):
        assert name in tools, name
    assert "highway" in tools["sim_frames"]["inputSchema"]["properties"]["sim"]["enum"]
    assert tools["model_publish"]["description"].startswith("ADMIN")


def test_publish_and_approve_need_explicit_confirm(conn):
    err, text = conn.call(
        "model_publish",
        {
            "bundle": "x",
            "name": "autoteach-x",
            "title": "t",
            "game": "g",
            "genre": "other",
            "license": "mit",
            "summary": "s",
            "score": "1/1",
            "confirm": False,
        },
    )
    assert err and "confirm=true" in text
    err, text = conn.call("model_approve", {"repo_id": "ruslanmv/autoteach-x"})
    assert err and "confirm=true" in text
    err, text = conn.call(
        "model_approve", {"repo_id": "ruslanmv/not-prefixed", "confirm": True}
    )
    assert err and "autoteach-" in text


def test_train_and_eval_refuse_unknown_runs_and_bundles(conn):
    err, text = conn.call("sim_train", {"sim": "flare", "runs": ["does-not-exist"]})
    assert err and "no recorded run" in text
    err, text = conn.call(
        "sim_eval", {"sim": "flare", "bundle": "../../etc", "runs": ["x"]}
    )
    assert err


def test_highway_frames_command_uses_shared_venv_and_a_screen(tmp_path, monkeypatch):
    srv = _server_module()
    monkeypatch.setattr(srv, "SIMS_DATA", tmp_path / "sims")
    for rel in ("bin/python", "Scripts/python.exe"):  # Linux/macOS and Windows venvs
        py = tmp_path / "sims" / "venv-metadrive" / rel
        py.parent.mkdir(parents=True, exist_ok=True)
        py.write_text("")
    assert srv._sim_python("highway").parent.parent.name == "venv-metadrive"
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(srv, "_on_windows", lambda: False)
    monkeypatch.setattr(srv.shutil, "which", lambda n: "/usr/bin/" + n)
    cmd, env = srv.sim_command(
        {"sim": "highway", "steps": 50}, Path("/py"), tmp_path / "o"
    )
    assert (
        cmd[:2] == ["xvfb-run", "-a"]
        and "--steps=50" in cmd
        and not any(c.startswith("--traffic") for c in cmd)
    )


def test_factory_results_are_parsed_and_datasets_are_fresh(monkeypatch):
    """Regression: the factory read a missing "output" key and returned nothing,
    and a retry stopped on "dataset already exists"."""
    srv = _server_module()
    res = srv._with_result(
        {
            "exit_code": 0,
            "stdout": 'log line\n{"job_id": "job_1", "state": "rejected"}\n',
            "stderr": "",
        }
    )
    assert res["result"] == {"job_id": "job_1", "state": "rejected"}
    assert "stdout" not in res
    plain = srv._with_result(
        {"exit_code": 1, "stdout": "x" * 5000, "stderr": "y" * 5000}
    )
    assert (
        "result" not in plain
        and len(plain["stdout"]) == 1500
        and len(plain["stderr"]) == 1500
    )

    seen = []
    monkeypatch.setattr(srv, "_run_dirs", lambda names: ["/runs/a"])
    monkeypatch.setattr(
        srv,
        "run",
        lambda cmd, timeout=0: seen.append(cmd) or {"stdout": "{}", "stderr": ""},
    )
    times = iter(["-1212000001", "-1212000002"])
    monkeypatch.setattr(srv.time, "strftime", lambda fmt: next(times))
    srv.t_sim_train({"sim": "highway", "runs": ["hw-a"]})
    srv.t_sim_train({"sim": "highway", "runs": ["hw-a"]})
    ids = [next(c for c in cmd if c.startswith("--dataset-id=")) for cmd in seen]
    assert ids[0] != ids[1] and all(
        i.startswith("--dataset-id=highway-hw-a-") for i in ids
    )


def test_eval_explains_a_rejected_job(monkeypatch, tmp_path):
    srv = _server_module()
    (tmp_path / "autoteach-highway" / "premium" / "runs" / "job_abc").mkdir(
        parents=True
    )
    monkeypatch.setattr(srv, "SIMS_DATA", tmp_path)
    with pytest.raises(srv.ToolError, match="kept no model"):
        srv._bundle_dir("job_abc")
    with pytest.raises(srv.ToolError, match="no training job"):
        srv._bundle_dir("job_zzz")


def test_carracing_records_without_a_screen_and_trains():
    srv = _server_module()
    assert "carracing" in srv.TRAIN_SIMS and srv.SIM_VENV["carracing"] == "metadrive"
    cmd, env = srv.sim_command(
        {"sim": "carracing", "steps": 600, "seed": 4}, Path("/py"), Path("/o")
    )
    assert (
        cmd[0] == str(Path("/py"))
        and "--tracks=3" in cmd
        and "--seed=4" in cmd
        and env is None
    )
    assert "xvfb-run" not in cmd


def test_factory_jobs_start_in_background_and_report(tmp_path, monkeypatch):
    srv = _server_module()
    assert {
        "factory_status",
        "factory_start",
        "factory_job",
        "factory_advise",
        "factory_scores",
        "smartbase_list",
        "smartbase_build",
        "smartbase_job",
    } <= set(srv.TOOLS)
    with pytest.raises(srv.ToolError, match="family"):
        srv.t_smartbase_build({"family": "gta"})
    monkeypatch.setattr(srv, "FACTORY_JOBS", tmp_path)
    with pytest.raises(srv.ToolError):
        srv.t_factory_start({"sim": "gta_v", "mode": "make"})
    with pytest.raises(srv.ToolError, match="no factory job"):
        srv.t_factory_job({"job": "nope"})
    (tmp_path / "j2").mkdir()
    (tmp_path / "j2" / "status.json").write_text(
        json.dumps({"state": "running", "pid": 99999999})
    )
    assert (
        srv.t_factory_job({"job": "j2"})["state"] == "stopped"
    )  # died without a result
    (tmp_path / "j3").mkdir()
    (tmp_path / "j3" / "status.json").write_text(
        json.dumps({"state": "running", "pid": __import__("os").getpid(), "job": "j3"})
    )
    with pytest.raises(srv.ToolError, match="still running"):
        srv.t_factory_start({"sim": "crafter", "mode": "make"})


def test_alive_check_never_signals_on_windows(monkeypatch):
    """Regression: os.kill(pid, 0) is CTRL_C_EVENT on Windows and interrupted CI."""
    srv = _server_module()
    assert srv._alive(__import__("os").getpid()) is True
    assert (
        srv._alive(99999999) is False
        and srv._alive("x") is False
        and srv._alive(0) is False
    )
    if __import__("os").name == "nt":
        return
    calls = []
    # Patch only the server module's view of os: setting the real os.name to "nt" made
    # pathlib build WindowsPath objects and crashed the rest of the pytest session.
    fake_os = __import__("types").SimpleNamespace(
        name="nt", kill=lambda *a: calls.append(a)
    )
    monkeypatch.setattr(srv, "os", fake_os)
    try:
        srv._alive(12345)
    except (AttributeError, OSError):
        pass  # no ctypes.windll here; the point is that os.kill is never used
    assert calls == []


def test_bot_arena_tools_list_tasks_and_refuse_final_or_unknown_runs(
    tmp_path, monkeypatch
):
    srv = _server_module()
    assert {"bot_tasks", "bot_task", "bot_arena_run", "bot_arena_job"} <= set(srv.TOOLS)
    listed = srv.t_bot_tasks({})
    ids = {t["id"] for t in listed["tasks"]}
    assert {"screeps", "battlesnake", "battlecode", "openttd", "luxai-s3"} <= ids
    for t in listed["tasks"]:  # every task points at its pre-declared rule doc
        assert (REPO / t["doc"]).exists(), t["doc"]
    one = srv.t_bot_task({"id": "screeps"})
    assert "Final test" in one["doc"] and one["task"]["bot"].endswith("planner.js")
    with pytest.raises(srv.ToolError, match="unknown task"):
        srv.t_bot_task({"id": "gta_online"})
    with pytest.raises(srv.ToolError, match="must be one of"):
        srv.t_bot_arena_run({"task": "gta_online"})
    # design runs only: no runner may name a final-test seed range or map
    finals = ["10001-10200", "3001-3010", "5001-5050", "Cake", "averyfineline"]
    for name, make in srv.ARENA_RUNS.items():
        cmd = " ".join(make(str(tmp_path / "r.jsonl")))
        assert not any(f in cmd for f in finals), (name, cmd)
    monkeypatch.setattr(srv, "ARENA_JOBS", tmp_path)
    with pytest.raises(srv.ToolError, match="no bot-arena job"):
        srv.t_bot_arena_job({"job": "nope"})
    (tmp_path / "j1").mkdir()
    (tmp_path / "j1" / "job.json").write_text(
        json.dumps({"job": "j1", "task": "battlesnake", "pid": 0, "cmd": []})
    )
    (tmp_path / "j1" / "results.jsonl").write_text('{"wins": 3}\nnot json\n')
    st = srv.t_bot_arena_job({"job": "j1"})
    assert st["state"] == "finished" and st["results"] == [{"wins": 3}]


def test_every_assistant_gets_the_same_connector_and_rules():
    mcp = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"][
        "bot-mmorpg-dev"
    ]
    gem = json.loads((REPO / ".gemini" / "settings.json").read_text(encoding="utf-8"))[
        "mcpServers"
    ]
    codex = (REPO / ".codex" / "config.toml").read_text(encoding="utf-8")
    script = "devtools/claude_connector/server.py"
    assert mcp["args"] == [script] and gem["bot-mmorpg-dev"]["args"] == [script]
    assert "[mcp_servers.bot-mmorpg-dev]" in codex and script in codex
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/lessons-learned.md" in agents
    assert (REPO / "docs" / "lessons-learned.md").exists()
    assert "docs/lessons-learned.md" in (REPO / "CLAUDE.md").read_text(encoding="utf-8")
    assert "CLAUDE.md" in agents and "bot_arena_run" in agents
    assert "@AGENTS.md" in (REPO / "GEMINI.md").read_text(encoding="utf-8")


def test_next_games_registry_is_consistent_and_checks_run_offline():
    """Owner's next-games list: valid status words, blockers explained, checks callable."""
    import importlib.util

    p = REPO / "devtools" / "next_games" / "feasibility.py"
    spec = importlib.util.spec_from_file_location("feasibility", p)
    fz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fz)
    reg = fz.load()
    assert fz.problems(reg) == []
    ids = [g["id"] for g in reg["games"]]
    for gid in (
        "beyond-all-reason",
        "starcraft2",
        "rocket-league",
        "zero-k",
        "xonotic",
        "veloren",
        "dota2",
    ):
        assert gid in ids
    bad = {
        "games": [
            {
                "id": "x",
                "status": "BLOCKED",
                "media": "NOPE",
                "publication": "PUBLISHED",
            }
        ]
    }
    msgs = " ".join(fz.problems(bad))
    assert (
        "BLOCKED without a blocker" in msgs
        and "media status" in msgs
        and "published without" in msgs
    )

    class Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    ok = fz.run_check(
        {"name": "u", "url": "https://example.invalid/x", "expect": 200},
        opener=lambda r, timeout: Resp(),
    )
    assert ok["ok"] and ok["detail"] == 200
    assert fz.run_check({"name": "p", "path": str(p)})["ok"]


def test_autoteach_tools_are_bounded(conn):
    specs = {t["name"]: t for t in conn.send("tools/list")["result"]["tools"]}
    spec = specs["autoteach_benchmark"]["inputSchema"]
    assert spec["additionalProperties"] is False
    assert spec["properties"]["frames"]["maximum"] == 64
    for args in ({"frames": 65}, {"frames": "8"}, {"repeat_run": True}, {"path": "."}):
        error, _ = conn.call("autoteach_benchmark", args)
        assert error
    error, text = conn.call("autoteach_coverage")
    assert not error
    result = json.loads(text)
    assert result["schema"] == "factory-coverage.v1"
    assert result["games_with_packages"] <= result["registered_packages"]


def test_autoteach_benchmark_offline(conn):
    pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    error, text = conn.call("autoteach_benchmark", {"frames": 8, "repeat_run": 2})
    assert not error, text
    result = json.loads(text)
    assert result["device"] == "cpu" and result["actions_equal"]
    assert result["windows"] == 4
    assert result["encoder_frames_including_warmup"] == {
        "full": 20,
        "cached": 8,
        "exact_repeat": 4,
    }


def test_team_orchestration_tools_are_listed_and_guarded(conn):
    tools = {t["name"]: t for t in conn.send("tools/list")["result"]["tools"]}
    for name in ("team_status", "pc_jobs", "pc_job_post", "team_messages", "pc_capture_check",
                 "video_ready_build", "models_backup"):  # fmt: skip
        assert name in tools and tools[name]["inputSchema"]["type"] == "object"
    # the worker runs fixed job kinds only, and installs need the owner's OK (checked before any network call)
    err, text = conn.call("pc_job_post", {"kind": "rm_rf", "params": {}})
    assert err and "unknown job kind" in text
    err, text = conn.call("pc_job_post", {"kind": "install_veloren", "params": {}})
    assert err and "owner's OK" in text
    err, text = conn.call("pc_capture_check", {"capture": "../../etc/passwd"})
    assert err and "<game>/<name>" in text
