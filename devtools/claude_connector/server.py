"""BOT-MMORPG-AI developer connector for Claude Code (a local MCP server).

It gives Claude Code first-hand access to the things a developer looks at
when debugging this app: the test suite, the linter, the FastAPI sidecar
and its captured errors, Premium AutoTeach jobs and lineage, ModelHub
models and the platform/session policy.

Design rules
------------
* Stdlib only. It must start even when the project's own dependencies are
  broken, because that is exactly when you need it. Anything that needs
  torch or ``bot_mmorpg`` runs in a child process with the project's
  Python (``probes.py``).
* Local first. Sidecar HTTP goes to loopback only. The ollabridge_* tools
  are the one exception: they call the OllaBridge gateway you configured
  (Cloud or Local), a few requests per call, through the app's own client.
* Read-mostly. The only things it changes are a sidecar it started itself
  (start/stop), demo runs written under ``.dev-data/claude/`` and requests
  you explicitly send to a loopback sidecar. It never edits source files,
  never touches ``active_model.json``, never pushes, never installs.
* Bounded. Every subprocess has a timeout and every answer is truncated.

Transport: MCP over stdio (newline-delimited JSON-RPC 2.0). Register it
with Claude Code through the repository's ``.mcp.json``.
"""

from __future__ import annotations

import ipaddress
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Callable

SERVER_NAME = "bot-mmorpg-dev"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL = "2025-06-18"
REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DEV_DATA = REPO / ".dev-data"
MAX_TEXT = 60_000


class ToolError(Exception):
    """A user-facing error: returned as an MCP tool error, not a crash."""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def project_python() -> str:
    """The interpreter that has the project's dependencies."""
    env = os.environ.get("BOTMMO_PYTHON", "").strip()
    if env:
        return env
    for cand in (
        REPO / ".venv" / "bin" / "python",
        REPO / ".venv" / "Scripts" / "python.exe",
    ):
        if cand.exists():
            return str(cand)
    return sys.executable


def clip(text: str, limit: int = MAX_TEXT) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return (
        text[:half] + f"\n... [{len(text) - limit} characters cut] ...\n" + text[-half:]
    )


def tail(text: str, lines: int) -> str:
    return "\n".join(text.splitlines()[-lines:])


def run(
    cmd: list[str], timeout: float, env: dict[str, str] | None = None
) -> dict[str, Any]:
    """Run a command (no shell) inside the repo with a hard timeout."""
    full_env = dict(os.environ)
    full_env["PYTHONPATH"] = os.pathsep.join(
        [str(REPO / "src"), str(REPO), full_env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    full_env.setdefault("PYTHONIOENCODING", "utf-8")
    if env:
        full_env.update(env)
    t0 = time.monotonic()
    try:
        p = subprocess.run(
            cmd,
            check=False,
            cwd=REPO,
            env=full_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") if isinstance(e.stdout, str) else ""
        return {
            "exit_code": None,
            "timed_out": True,
            "seconds": round(time.monotonic() - t0, 1),
            "stdout": out,
            "stderr": "",
        }
    except FileNotFoundError as e:
        raise ToolError(f"command not found: {cmd[0]} ({e})") from e
    return {
        "exit_code": p.returncode,
        "timed_out": False,
        "seconds": round(time.monotonic() - t0, 1),
        "stdout": p.stdout,
        "stderr": p.stderr,
    }


def probe(name: str, args: dict[str, Any] | None = None, timeout: float = 120) -> Any:
    r = run(
        [project_python(), str(HERE / "probes.py"), name, json.dumps(args or {})],
        timeout=timeout,
    )
    if r["timed_out"]:
        raise ToolError(f"probe {name} timed out after {timeout}s")
    out = r["stdout"].strip().splitlines()
    if not out:
        raise ToolError(
            f"probe {name} printed nothing. stderr:\n{tail(r['stderr'], 40)}"
        )
    return json.loads(out[-1])


def inside(base: Path, candidate: str | os.PathLike[str]) -> Path:
    """Resolve ``candidate`` (relative to the repo) and require it under ``base``."""
    p = Path(candidate)
    if not p.is_absolute():
        p = REPO / p
    p = p.resolve()
    b = base.resolve()
    if p != b and b not in p.parents:
        raise ToolError(f"path {candidate!r} is outside {b}")
    return p


def allowed_data_roots() -> list[Path]:
    roots = [REPO]
    env = os.environ.get("MODELHUB_DATA_ROOT", "").strip()
    if env:
        roots.append(Path(env).expanduser().resolve())
    return roots


def data_root(arg: str | None) -> Path:
    """A data root the connector may read: the repo (incl. .dev-data) or MODELHUB_DATA_ROOT."""
    if not arg:
        env = os.environ.get("MODELHUB_DATA_ROOT", "").strip()
        if env:
            return Path(env).expanduser().resolve()
        return DEV_DATA if (DEV_DATA / "premium").exists() else REPO
    errors = []
    for base in allowed_data_roots():
        try:
            return inside(base, arg)
        except ToolError as e:
            errors.append(str(e))
    raise ToolError("; ".join(errors))


def read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def is_loopback_url(url: str) -> bool:
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if u.scheme != "http" or not u.hostname:
        return False
    if u.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(u.hostname).is_loopback
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# sidecar management
# ---------------------------------------------------------------------------


class Sidecar:
    """At most one dev sidecar started by this connector, plus an optional attached one."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen[str] | None = None
        self.url: str | None = None
        self.token: str | None = None
        self.data_root: Path | None = None
        self.log: deque[str] = deque(maxlen=2000)
        self.lock = threading.Lock()
        env_url = os.environ.get("BOTMMO_SIDECAR_URL", "").strip()
        if env_url:
            if not is_loopback_url(env_url):
                print(
                    f"[{SERVER_NAME}] ignoring non-loopback BOTMMO_SIDECAR_URL",
                    file=sys.stderr,
                )
            else:
                self.url = env_url.rstrip("/")
                self.token = os.environ.get("BOTMMO_SIDECAR_TOKEN", "") or None

    def owned_running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _reader(self, stream, ready: threading.Event) -> None:
        for line in stream:
            line = line.rstrip("\n")
            self.log.append(line)
            if line.startswith("READY url="):
                parts = dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
                self.url = parts.get("url", "").rstrip("/")
                self.token = parts.get("token") or self.token
                ready.set()

    def start(self, root: Path, timeout: float) -> dict[str, Any]:
        with self.lock:
            if self.owned_running():
                return {"already_running": True, **self.describe()}
            root.mkdir(parents=True, exist_ok=True)
            self.log.clear()
            self.url = None
            self.token = secrets.token_urlsafe(18)
            self.data_root = root
            env = dict(os.environ)
            env["PYTHONPATH"] = os.pathsep.join([str(REPO / "src"), str(REPO)])
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            self.proc = subprocess.Popen(
                [
                    project_python(),
                    str(REPO / "backend" / "entry_main.py"),
                    "--port",
                    "0",
                    "--token",
                    self.token,
                    "--resource-root",
                    str(REPO),
                    "--data-root",
                    str(root),
                ],
                cwd=REPO,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            ready = threading.Event()
            threading.Thread(
                target=self._reader, args=(self.proc.stdout, ready), daemon=True
            ).start()
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if ready.wait(0.25):
                return {
                    "started": True,
                    "seconds": round(time.monotonic() - t0, 1),
                    **self.describe(),
                }
            if self.proc.poll() is not None:
                code = self.proc.returncode
                raise ToolError(
                    f"sidecar exited with code {code} before READY. Output:\n"
                    + "\n".join(list(self.log)[-60:])
                )
        self.stop()
        raise ToolError(
            f"sidecar did not print READY within {timeout}s (stopped it). Output:\n"
            + "\n".join(list(self.log)[-60:])
        )

    def stop(self) -> dict[str, Any]:
        with self.lock:
            if self.proc is None:
                return {
                    "stopped": False,
                    "reason": "this connector has not started a sidecar",
                }
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
            code = self.proc.returncode
            self.proc = None
            self.url = None
            return {"stopped": True, "exit_code": code}

    def describe(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "owned_by_connector": self.proc is not None,
            "running": self.owned_running() if self.proc is not None else None,
            "pid": self.proc.pid if self.proc is not None else None,
            "data_root": str(self.data_root) if self.data_root else None,
        }

    def request(
        self, method: str, path: str, body: Any = None, timeout: float = 30
    ) -> dict[str, Any]:
        if not self.url:
            raise ToolError(
                "no sidecar: call sidecar_start, or set BOTMMO_SIDECAR_URL and "
                "BOTMMO_SIDECAR_TOKEN for an app that is already running"
            )
        if not path.startswith("/") or "://" in path or ".." in path:
            raise ToolError("path must be an absolute API path such as /health")
        url = self.url + path
        if not is_loopback_url(url):
            raise ToolError("refusing a non-loopback URL")
        data = None
        headers = {"Accept": "application/json"}
        if self.token:
            headers["X-Auth-Token"] = self.token
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            url, data=data, method=method.upper(), headers=headers
        )
        # Loopback only: never go through an HTTP proxy.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                status = resp.status
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            status = e.code
        except (urllib.error.URLError, OSError) as e:
            raise ToolError(f"sidecar not reachable at {self.url}: {e}") from e
        try:
            payload: Any = json.loads(raw)
        except ValueError:
            payload = raw
        return {"status": status, "body": payload}


SIDECAR = Sidecar()


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------

TOOLS: dict[str, dict[str, Any]] = {}


def tool(name: str, description: str, schema: dict[str, Any] | None = None):
    def deco(fn: Callable[[dict[str, Any]], Any]):
        TOOLS[name] = {
            "fn": fn,
            "spec": {
                "name": name,
                "description": description,
                "inputSchema": schema or {"type": "object", "properties": {}},
            },
        }
        return fn

    return deco


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    s: dict[str, Any] = {
        "type": "object",
        "properties": props,
        "additionalProperties": False,
    }
    if required:
        s["required"] = required
    return s


PROJECT_MAP = """\
BOT-MMORPG-AI layout (what to open for what)

App shell
  src-tauri/src/main.rs        Tauri 1.x commands; spawns the Python sidecar; premium_api allowlist
  tauri-ui/                    launcher UI (index.html, main.js, js/premium.js, wizard.js)
  backend/entry_main.py        sidecar entry point -> modelhub.tauri.main
  modelhub/tauri.py            FastAPI sidecar: /health, /diagnostics, /modelhub/*, /jobs, /premium/*
  modelhub/diagnostics/        captured exceptions -> GET /diagnostics/recent(/ai|/markdown)
  modelhub/jobs/               legacy training/recording job runner

Training and models
  src/bot_mmorpg/scripts/train_model.py     legacy trainer (train_epoch, validate)
  src/bot_mmorpg/scripts/models_pytorch.py  model registry (get_model, save_model)
  <data_root>/trained_models/<game>/<model_id>/metadata.json   ModelHub entries

Premium AutoTeach plugin
  src/bot_mmorpg/plugins/platform_bridge/   capabilities, platforms/connectors/games, session policy,
                                            frame sources, CourierGrid research simulator
  src/bot_mmorpg/plugins/ai_training/       schemas (plan + hash), runner (jobs, lineage), dataset,
                                            evaluation (gate), export, gateway (OllaBridge), api, cli
  <data_root>/premium/{jobs,runs,datasets,lineage}/   persisted state

Docs: docs/ai-training-studio*.md, docs/premium-autoteach-*.md, scripts/debug_recipe.txt
Tests: tests/ (pytest). CI lints src/ and tests/ with ruff and runs pytest.

Debug ladder: run_tests on the area -> sidecar_start -> sidecar_status -> recent_errors
-> premium_job (error_trace) -> premium_demo to reproduce offline.
"""


@tool(
    "project_map",
    "Where things live in BOT-MMORPG-AI, the git branch and uncommitted changes.",
)
def t_project_map(_: dict[str, Any]) -> str:
    git = shutil.which("git")
    extra = ""
    if git:
        b = run([git, "rev-parse", "--abbrev-ref", "HEAD"], 15)["stdout"].strip()
        h = run([git, "log", "-1", "--format=%h %s"], 15)["stdout"].strip()
        st = run([git, "status", "--short"], 15)["stdout"].strip() or "(clean)"
        extra = f"\nGit: branch {b}, last commit {h}\nWorking tree:\n{clip(st, 4000)}\n"
    return PROJECT_MAP + extra


@tool(
    "environment_check",
    "Python, torch/CUDA, FastAPI, httpx and tool versions, and whether the project's packages "
    "import. Run this first when anything fails to start.",
)
def t_env(_: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "repo": str(REPO),
        "project_python": project_python(),
        "connector_python": sys.version.split()[0],
    }
    try:
        out["project"] = probe("env", timeout=180)
    except ToolError as e:
        out["project_error"] = str(e)
    tools = {}
    for name, args in (
        ("ruff", ["--version"]),
        ("node", ["--version"]),
        ("cargo", ["--version"]),
        ("git", ["--version"]),
        ("uv", ["--version"]),
    ):
        exe = shutil.which(name)
        if not exe and name == "ruff":
            cand = Path(project_python()).parent / "ruff"
            exe = str(cand) if cand.exists() else None
        tools[name] = run([exe, *args], 20)["stdout"].strip() if exe else "not found"
    out["tools"] = tools
    return out


def _test_target(target: str) -> str:
    node, _, rest = target.partition("::")
    inside(REPO / "tests", node)  # validates the file/dir part
    return node + ("::" + rest if rest else "")


@tool(
    "run_tests",
    "Run pytest on a file, directory or node id under tests/ (default: all tests). "
    "Returns the exit code, the summary and the failure details.",
    _obj(
        {
            "target": {
                "type": "string",
                "description": "e.g. tests/test_autoteach_runner.py or tests/x.py::test_y",
            },
            "keyword": {"type": "string", "description": "pytest -k expression"},
            "timeout_s": {
                "type": "integer",
                "minimum": 10,
                "maximum": 1800,
                "default": 600,
            },
            "verbose": {"type": "boolean", "default": False},
        }
    ),
)
def t_run_tests(a: dict[str, Any]) -> dict[str, Any]:
    target = _test_target(a.get("target") or "tests")
    cmd = [
        project_python(),
        "-m",
        "pytest",
        target,
        "-q",
        "-p",
        "no:cacheprovider",
        "--tb=short",
    ]
    if a.get("verbose"):
        cmd.append("-v")
    if a.get("keyword"):
        cmd += ["-k", str(a["keyword"])]
    r = run(cmd, timeout=float(a.get("timeout_s") or 600))
    out = r["stdout"]
    summary = next(
        (
            ln
            for ln in reversed(out.splitlines())
            if " passed" in ln or " failed" in ln or " error" in ln
        ),
        "",
    )
    return {
        "command": " ".join(cmd[1:]),
        "exit_code": r["exit_code"],
        "timed_out": r["timed_out"],
        "seconds": r["seconds"],
        "summary": summary.strip("= "),
        "output": clip(out if r["exit_code"] else tail(out, 30)),
        "stderr": clip(tail(r["stderr"], 60), 8000),
    }


def _changed_python_files(base: str) -> list[str]:
    git = shutil.which("git")
    if not git:
        return []
    names = set()
    for cmd in (
        [git, "diff", "--name-only", "--diff-filter=d", f"{base}...HEAD"],
        [git, "diff", "--name-only", "--diff-filter=d"],
        [git, "ls-files", "--others", "--exclude-standard"],
    ):
        names.update(run(cmd, 30)["stdout"].split())
    return sorted(n for n in names if n.endswith(".py") and (REPO / n).exists())


def _ruff() -> list[str]:
    exe = shutil.which("ruff")
    if exe:
        return [exe]
    return [project_python(), "-m", "ruff"]


@tool(
    "lint",
    "ruff check + ruff format --check, the same tools CI runs. Default: the Python files changed "
    "against the base branch (the existing code has many pre-existing findings).",
    _obj(
        {
            "paths": {"type": "array", "items": {"type": "string"}},
            "base": {"type": "string", "default": "origin/master"},
        }
    ),
)
def t_lint(a: dict[str, Any]) -> dict[str, Any]:
    paths = a.get("paths") or _changed_python_files(a.get("base") or "origin/master")
    if not paths:
        return {"message": "no changed Python files to lint"}
    rel = [str(inside(REPO, p).relative_to(REPO)) for p in paths]
    check = run([*_ruff(), "check", *rel], 180)
    fmt = run([*_ruff(), "format", "--check", *rel], 180)
    return {
        "files": rel,
        "check_exit": check["exit_code"],
        "check": clip(check["stdout"] + check["stderr"], 20000),
        "format_exit": fmt["exit_code"],
        "format": clip(fmt["stdout"] + fmt["stderr"], 8000),
    }


@tool(
    "sidecar_start",
    "Start the FastAPI sidecar from source on a loopback port with a fresh token (like "
    "`make dev-sidecar`), using a dev data root (default .dev-data). Only one at a time.",
    _obj(
        {
            "data_root": {
                "type": "string",
                "description": "under the repo; default .dev-data",
            },
            "timeout_s": {
                "type": "integer",
                "minimum": 5,
                "maximum": 300,
                "default": 90,
            },
        }
    ),
)
def t_sidecar_start(a: dict[str, Any]) -> dict[str, Any]:
    root = inside(REPO, a.get("data_root") or ".dev-data")
    return SIDECAR.start(root, float(a.get("timeout_s") or 90))


@tool(
    "sidecar_stop",
    "Stop the sidecar this connector started. Never touches other processes.",
)
def t_sidecar_stop(_: dict[str, Any]) -> dict[str, Any]:
    return SIDECAR.stop()


@tool(
    "sidecar_status",
    "Health of the sidecar: /health, /diagnostics and /premium/status in one call.",
)
def t_sidecar_status(_: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"sidecar": SIDECAR.describe()}
    for path in ("/health", "/diagnostics", "/premium/status"):
        try:
            out[path] = SIDECAR.request("GET", path)
        except ToolError as e:
            out[path] = {"error": str(e)}
    return out


@tool(
    "sidecar_logs",
    "Recent stdout/stderr lines of the sidecar this connector started.",
    _obj({"lines": {"type": "integer", "minimum": 1, "maximum": 2000, "default": 200}}),
)
def t_sidecar_logs(a: dict[str, Any]) -> str:
    lines = list(SIDECAR.log)[-int(a.get("lines") or 200) :]
    return "\n".join(lines) or "(no output captured; start one with sidecar_start)"


@tool(
    "recent_errors",
    "Exceptions the sidecar captured (GET /diagnostics/recent/ai), with file and line.",
    _obj({"limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20}}),
)
def t_recent_errors(a: dict[str, Any]) -> Any:
    return SIDECAR.request(
        "GET", f"/diagnostics/recent/ai?limit={int(a.get('limit') or 20)}"
    )


@tool(
    "sidecar_request",
    "Send one request to the loopback sidecar (auth header added). Use for any route, e.g. "
    "GET /premium/catalog or POST /premium/plan.",
    _obj(
        {
            "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"]},
            "path": {"type": "string"},
            "body": {"description": "JSON body for POST/PUT"},
            "timeout_s": {
                "type": "integer",
                "minimum": 1,
                "maximum": 300,
                "default": 30,
            },
        },
        ["method", "path"],
    ),
)
def t_sidecar_request(a: dict[str, Any]) -> Any:
    return SIDECAR.request(
        a["method"], a["path"], a.get("body"), float(a.get("timeout_s") or 30)
    )


def _job_summary(d: dict[str, Any]) -> dict[str, Any]:
    plan = d.get("plan", {})
    return {
        "job_id": d.get("job_id"),
        "state": d.get("state"),
        "reason": d.get("reason"),
        "game": plan.get("game_id"),
        "task": plan.get("task_id"),
        "mode": plan.get("mode"),
        "effort": plan.get("effort"),
        "created_at": d.get("created_at"),
        "finished_at": d.get("finished_at"),
        "has_error_trace": "error_trace" in (d.get("artifacts") or {}),
    }


@tool(
    "premium_jobs",
    "List Premium AutoTeach jobs persisted under <data_root>/premium/jobs, newest first.",
    _obj(
        {"data_root": {"type": "string"}, "limit": {"type": "integer", "default": 20}}
    ),
)
def t_premium_jobs(a: dict[str, Any]) -> dict[str, Any]:
    root = data_root(a.get("data_root"))
    jobs_dir = root / "premium" / "jobs"
    rows, errors = [], []
    for p in jobs_dir.glob("job_*.json") if jobs_dir.exists() else []:
        try:
            rows.append(_job_summary(read_json(p)))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{p.name}: {type(e).__name__}: {e}")
    rows.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return {
        "data_root": str(root),
        "jobs": rows[: int(a.get("limit") or 20)],
        "unreadable": errors,
    }


@tool(
    "premium_job",
    "Full record of one AutoTeach job: plan, state history, metrics, artifacts, error trace, "
    "and the files in its run folder.",
    _obj({"job_id": {"type": "string"}, "data_root": {"type": "string"}}, ["job_id"]),
)
def t_premium_job(a: dict[str, Any]) -> dict[str, Any]:
    root = data_root(a.get("data_root"))
    job_id = str(a["job_id"])
    if not job_id.startswith("job_") or not job_id[4:].isalnum():
        raise ToolError("job_id looks like job_<hex>")
    p = root / "premium" / "jobs" / f"{job_id}.json"
    if not p.exists():
        raise ToolError(f"no record {p}")
    rec = read_json(p)
    run_dir = root / "premium" / "runs" / job_id
    files = []
    if run_dir.exists():
        for f in sorted(run_dir.rglob("*")):
            if f.is_file():
                files.append(f"{f.relative_to(run_dir)} ({f.stat().st_size} B)")
    rec["run_files"] = files[:200]
    return rec


@tool(
    "premium_lineage",
    "Accepted/rejected model versions, the current one and rollback events for a game+task.",
    _obj(
        {
            "game_id": {"type": "string"},
            "task_id": {"type": "string"},
            "data_root": {"type": "string"},
        },
        ["game_id", "task_id"],
    ),
)
def t_premium_lineage(a: dict[str, Any]) -> Any:
    root = data_root(a.get("data_root"))
    safe = lambda s: "".join(c for c in str(s) if c.isalnum() or c in "_-")
    p = (
        root
        / "premium"
        / "lineage"
        / f"{safe(a['game_id'])}__{safe(a['task_id'])}.json"
    )
    if not p.exists():
        return {"path": str(p), "exists": False}
    return read_json(p)


@tool(
    "premium_policy",
    "Explain whether a game/platform/connector/mode session is allowed and why (the same "
    "fail-closed policy the app uses). Omit everything to get the full catalog.",
    _obj(
        {
            "game_id": {"type": "string"},
            "platform_id": {"type": "string"},
            "connector_id": {"type": "string"},
            "mode": {
                "type": "string",
                "enum": ["visual_only", "human_demonstration", "simulator_teacher"],
            },
        }
    ),
)
def t_premium_policy(a: dict[str, Any]) -> Any:
    if not a.get("game_id"):
        return probe("catalog")
    return probe("session", a)


@tool(
    "premium_plan",
    "Propose and validate a plan (with its approval hash) for wizard selections, without "
    "running anything. Useful to reproduce a 422 from the UI.",
    _obj(
        {
            "selection": {
                "type": "object",
                "description": "game_id, platform_id, connector_id, mode, task_id, teacher_route, effort, ...",
            }
        },
        ["selection"],
    ),
)
def t_premium_plan(a: dict[str, Any]) -> Any:
    return probe("plan", a["selection"])


@tool(
    "premium_demo",
    "Reproduce the AutoTeach pipeline offline (CPU, network denied) in a fresh folder under "
    ".dev-data/claude/. visual takes ~10 s; simulator quick ~3 min.",
    _obj(
        {
            "mode": {
                "type": "string",
                "enum": ["visual", "simulator"],
                "default": "visual",
            },
            "effort": {
                "type": "string",
                "enum": ["quick", "balanced", "advanced"],
                "default": "quick",
            },
            "timeout_s": {
                "type": "integer",
                "minimum": 30,
                "maximum": 3600,
                "default": 900,
            },
        }
    ),
)
def t_premium_demo(a: dict[str, Any]) -> dict[str, Any]:
    mode = a.get("mode") or "visual"
    effort = a.get("effort") or "quick"
    if mode not in ("visual", "simulator") or effort not in (
        "quick",
        "balanced",
        "advanced",
    ):
        raise ToolError(
            "mode must be visual|simulator and effort quick|balanced|advanced"
        )
    out_dir = (
        DEV_DATA / "claude" / f"demo_{mode}_{effort}_{time.strftime('%Y%m%d-%H%M%S')}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    result_file = out_dir / "result.json"
    r = run(
        [
            project_python(),
            "-m",
            "bot_mmorpg.plugins.ai_training.cli",
            "demo",
            "--mode",
            mode,
            "--effort",
            effort,
            "--data-root",
            str(out_dir),
            "--json-out",
            str(result_file),
        ],
        timeout=float(a.get("timeout_s") or 900),
    )
    out: dict[str, Any] = {
        "data_root": str(out_dir),
        "exit_code": r["exit_code"],
        "timed_out": r["timed_out"],
        "seconds": r["seconds"],
    }
    if result_file.exists():
        rec = read_json(result_file)
        out["job"] = _job_summary(rec)
        out["metrics"] = rec.get("metrics")
        if (rec.get("artifacts") or {}).get("error_trace"):
            out["error_trace"] = rec["artifacts"]["error_trace"]
    else:
        out["stdout"] = clip(tail(r["stdout"], 80), 10000)
        out["stderr"] = clip(tail(r["stderr"], 80), 10000)
    return out


@tool(
    "modelhub_models",
    "Trained models on disk (<data_root>/trained_models/<game>/<id>/metadata.json) and which one "
    "active_model.json points to. Read only.",
    _obj({"data_root": {"type": "string"}, "game_id": {"type": "string"}}),
)
def t_modelhub_models(a: dict[str, Any]) -> dict[str, Any]:
    root = data_root(a.get("data_root"))
    base = root / "trained_models"
    models = []
    if base.exists():
        games = [base / a["game_id"]] if a.get("game_id") else sorted(base.iterdir())
        for g in games:
            if not g.is_dir():
                continue
            for m in sorted(g.iterdir()):
                meta = m / "metadata.json"
                if not meta.exists():
                    continue
                try:
                    d = read_json(meta)
                except Exception as e:  # noqa: BLE001
                    models.append({"path": str(m), "error": f"{type(e).__name__}: {e}"})
                    continue
                models.append(
                    {
                        "game": g.name,
                        "model_id": m.name,
                        "status": d.get("status"),
                        "architecture": d.get("architecture") or d.get("model_type"),
                        "created_at": d.get("created_at"),
                        "files": sorted(f.name for f in m.iterdir())[:30],
                    }
                )
    active = None
    for cand in (root / "active_model.json", REPO / "active_model.json"):
        if cand.exists():
            try:
                active = {"path": str(cand), "value": read_json(cand)}
            except Exception as e:  # noqa: BLE001
                active = {"path": str(cand), "error": str(e)}
            break
    return {"data_root": str(root), "models": models, "active_model": active}


_OB_ROUTE = {"type": "string", "enum": ["cloud", "local"], "default": "cloud"}


@tool(
    "ollabridge_models",
    "Models/routes the OllaBridge gateway lists (Cloud by default: the device paired into "
    "~/.config/botmmo/pair.json or BOTMMO_OLLABRIDGE_CLOUD_KEY; Local: BOTMMO_OLLABRIDGE_LOCAL_URL). "
    "One request. The credential is never returned.",
    _obj({"route": _OB_ROUTE}),
)
def t_ob_models(a: dict[str, Any]) -> Any:
    return probe("ollabridge", {"route": a.get("route", "cloud"), "action": "models"})


@tool(
    "ollabridge_preflight",
    "Run the app's own multimodal preflight against a model: listed? local or cloud? can it "
    "read a synthetic red image? Two requests. Free routes are free; a route with paid rungs "
    "may cost a fraction of a cent if the account authorises paid fallback.",
    _obj({"model": {"type": "string"}, "route": _OB_ROUTE}, ["model"]),
)
def t_ob_preflight(a: dict[str, Any]) -> Any:
    return probe(
        "ollabridge",
        {"route": a.get("route", "cloud"), "action": "preflight", "model": a["model"]},
    )


@tool(
    "ollabridge_chat",
    "One text prompt to a gateway model through the app's client (strict about model "
    "substitution; route aliases report the upstream that answered). Two requests.",
    _obj(
        {
            "model": {"type": "string"},
            "prompt": {"type": "string"},
            "max_tokens": {
                "type": "integer",
                "minimum": 1,
                "maximum": 1000,
                "default": 300,
            },
            "route": _OB_ROUTE,
        },
        ["model", "prompt"],
    ),
)
def t_ob_chat(a: dict[str, Any]) -> Any:
    return probe(
        "ollabridge",
        {
            "route": a.get("route", "cloud"),
            "action": "chat",
            "model": a["model"],
            "prompt": a["prompt"],
            "max_tokens": a.get("max_tokens", 300),
        },
    )


@tool(
    "debug_recipe", "The project's own tiered debug recipe (scripts/debug_recipe.txt)."
)
def t_debug_recipe(_: dict[str, Any]) -> str:
    p = REPO / "scripts" / "debug_recipe.txt"
    return (
        p.read_text(encoding="utf-8")
        if p.exists()
        else "scripts/debug_recipe.txt not found"
    )


# ---------------------------------------------------------------------------
# MCP stdio loop
# ---------------------------------------------------------------------------


def _result_content(value: Any) -> list[dict[str, Any]]:
    text = value if isinstance(value, str) else json.dumps(value, indent=2, default=str)
    return [{"type": "text", "text": clip(text)}]


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    mid = msg.get("id")
    is_request = "id" in msg
    if method == "initialize":
        proto = (msg.get("params") or {}).get("protocolVersion") or DEFAULT_PROTOCOL
        result: Any = {
            "protocolVersion": proto,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Developer tools for BOT-MMORPG-AI. Start with project_map or environment_check; "
                "run_tests/lint to verify a change; sidecar_start + sidecar_status + recent_errors "
                "to debug the backend; premium_* to inspect AutoTeach jobs and policy; ollabridge_* to check the "
                "gateway models the app's teacher would use."
            ),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [t["spec"] for t in TOOLS.values()]}
    elif method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        entry = TOOLS.get(name)
        if entry is None:
            return _error(mid, -32602, f"unknown tool {name!r}")
        try:
            value = entry["fn"](params.get("arguments") or {})
            result = {"content": _result_content(value), "isError": False}
        except ToolError as e:
            result = {"content": _result_content(str(e)), "isError": True}
        except Exception as e:  # noqa: BLE001 -- a tool bug must not kill the server
            import traceback

            result = {
                "content": _result_content(
                    f"internal error in {name}: {type(e).__name__}: {e}\n{traceback.format_exc()[-2000:]}"
                ),
                "isError": True,
            }
    elif isinstance(method, str) and method.startswith("notifications/"):
        return None
    else:
        if not is_request:
            return None
        return _error(mid, -32601, f"method not found: {method}")
    if not is_request:
        return None
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def serve(stdin=None, stdout=None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    write_lock = threading.Lock()

    def send(obj: dict[str, Any]) -> None:
        with write_lock:
            stdout.write(json.dumps(obj) + "\n")
            stdout.flush()

    try:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                send(_error(None, -32700, "parse error"))
                continue
            batch = msg if isinstance(msg, list) else [msg]
            for m in batch:
                if not isinstance(m, dict):
                    send(_error(None, -32600, "invalid request"))
                    continue
                resp = handle(m)
                if resp is not None:
                    send(resp)
    finally:
        if SIDECAR.owned_running():
            SIDECAR.stop()


if __name__ == "__main__":
    # Keep stdout for protocol messages only.
    serve()
