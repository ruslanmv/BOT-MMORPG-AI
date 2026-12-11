"""Probes the Claude Code connector runs inside the project's own Python.

The connector server itself is stdlib-only, so it can start even when the
project's dependencies are broken. Anything that needs the project's code
(torch, numpy, ``bot_mmorpg``) runs here, in a child process, and answers
with one JSON object on stdout.

Usage (the connector does this for you)::

    python devtools/claude_connector/probes.py <probe> '<json args>'
"""

from __future__ import annotations

import importlib
import json
import platform
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (REPO / "src", REPO):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _version(mod: str) -> str | None:
    try:
        m = importlib.import_module(mod)
    except Exception as e:  # noqa: BLE001 -- report, don't crash
        return f"unavailable ({type(e).__name__}: {e})"
    return str(getattr(m, "__version__", "installed"))


def probe_env(_: dict) -> dict:
    out = {
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.platform(),
        "packages": {
            m: _version(m)
            for m in (
                "numpy",
                "torch",
                "torchvision",
                "fastapi",
                "uvicorn",
                "httpx",
                "cv2",
                "pytest",
            )
        },
    }
    try:
        import torch

        out["cuda_available"] = bool(torch.cuda.is_available())
        if out["cuda_available"]:
            out["gpu"] = torch.cuda.get_device_name(0)
    except Exception as e:  # noqa: BLE001
        out["cuda_available"] = False
        out["torch_error"] = f"{type(e).__name__}: {e}"
    for mod in (
        "bot_mmorpg.plugins.ai_training",
        "bot_mmorpg.plugins.platform_bridge",
        "modelhub",
    ):
        try:
            importlib.import_module(mod)
            out.setdefault("imports", {})[mod] = "ok"
        except Exception as e:  # noqa: BLE001
            out.setdefault("imports", {})[mod] = f"{type(e).__name__}: {e}"
    return out


def probe_catalog(_: dict) -> dict:
    from bot_mmorpg.plugins.platform_bridge.platform_profiles import public_catalog

    return public_catalog()


def probe_session(args: dict) -> dict:
    from bot_mmorpg.plugins.platform_bridge.session_policy import decide_session

    decision = decide_session(
        args.get("game_id", ""),
        args.get("platform_id", ""),
        args.get("connector_id", ""),
        args.get("mode", "visual_only"),
    )
    return decision.to_dict()


def probe_plan(args: dict) -> dict:
    from bot_mmorpg.plugins.ai_training.advisor import hardware_report, propose_plan

    plan = propose_plan(args, hardware_report())
    return {"plan": plan.to_dict(), "plan_hash": plan.plan_hash}


CLOUD_DEFAULT = "https://app.ollabridge.com/v1"
PAIRING_FILE = Path.home() / ".config" / "botmmo" / "pair.json"


def _gateway_client(route: str, model: str, max_requests: int):
    """Build the app's own OllaBridge client. Credentials never leave this process."""
    import os

    from bot_mmorpg.plugins.ai_training.gateway import GatewayConfig, OllaBridgeClient

    if route == "cloud":
        key = os.environ.get("BOTMMO_OLLABRIDGE_CLOUD_KEY", "").strip()
        if not key and PAIRING_FILE.exists():
            key = json.loads(PAIRING_FILE.read_text(encoding="utf-8")).get(
                "device_token", ""
            )
        base = (
            os.environ.get("BOTMMO_OLLABRIDGE_CLOUD_URL", "").strip() or CLOUD_DEFAULT
        )
        cfg = GatewayConfig(
            route="cloud",
            base_url=base,
            model=model or "_list_only_",
            api_key=key,
            cloud_consent=True,
            max_requests=max_requests,
            timeout_s=90,
        )
    else:
        base = (
            os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_URL", "").strip()
            or "http://127.0.0.1:11435/v1"
        )
        cfg = GatewayConfig(
            route="local",
            base_url=base,
            model=model or "_list_only_",
            api_key=os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_KEY", ""),
            max_requests=max_requests,
            timeout_s=90,
        )
    return OllaBridgeClient(cfg), bool(cfg.api_key)


def probe_ollabridge(args: dict) -> dict:
    from bot_mmorpg.plugins.ai_training.gateway import GatewayError

    route = args.get("route", "cloud")
    action = args.get("action", "models")
    model = str(args.get("model", ""))
    max_requests = max(1, min(int(args.get("max_requests", 3)), 10))
    client, has_key = _gateway_client(route, model, max_requests)
    out: dict = {"route": route, "base_url": client.cfg.base_url, "credential": has_key}
    try:
        if action == "models":
            out["models"] = [
                {
                    k: m.get(k)
                    for k in (
                        "id",
                        "display_name",
                        "description",
                        "source",
                        "x_source",
                        "x_kind",
                        "x_available",
                        "x_status",
                    )
                    if m.get(k) is not None
                }
                for m in client.list_models()
            ]
        elif action == "preflight":
            out["preflight"] = client.preflight().to_dict()
        elif action == "chat":
            client.list_models()  # learn whether the id is a route alias
            out["reply"] = client.chat(
                [{"role": "user", "content": str(args.get("prompt", ""))[:4000]}],
                max_tokens=max(1, min(int(args.get("max_tokens", 300)), 1000)),
            )
            out["served_model"] = client.last_served_model
        else:
            out["error"] = f"unknown action {action!r}"
    except GatewayError as e:
        out["error"] = f"{e.code}: {e}"
    out["requests_used"] = client.requests_used
    out["audit"] = client.audit
    return out


PROBES = {
    "ollabridge": probe_ollabridge,
    "env": probe_env,
    "catalog": probe_catalog,
    "session": probe_session,
    "plan": probe_plan,
}


def main(argv: list[str]) -> int:
    name = argv[1] if len(argv) > 1 else ""
    args = json.loads(argv[2]) if len(argv) > 2 else {}
    fn = PROBES.get(name)
    if fn is None:
        print(
            json.dumps({"error": f"unknown probe {name!r}", "probes": sorted(PROBES)})
        )
        return 2
    try:
        result = fn(args)
    except Exception as e:  # noqa: BLE001
        import traceback

        print(
            json.dumps(
                {
                    "error": f"{type(e).__name__}: {e}",
                    "trace": traceback.format_exc()[-3000:],
                }
            )
        )
        return 1
    print(json.dumps(result, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
