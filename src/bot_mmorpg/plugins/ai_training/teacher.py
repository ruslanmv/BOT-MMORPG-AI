"""AutoTeach "AI Teacher" settings: saved preferences and model discovery.

Three teacher choices for visual learning:
  * ``none``             built-in offline learning (default, no account, no network)
  * ``ollabridge_local`` the user's own OllaBridge Local endpoint (loopback only)
  * ``ollabridge_cloud`` optional OllaBridge Cloud hosted routes for a signed-in account

Only non-secret preferences are saved (route and model ids). Keys stay where they
already live (environment or the sidecar's pair.json). A saved cloud preference
never starts cloud activity by itself: each plan still needs fresh consent.

OllaBridge Cloud's ``/v1/models`` reports ``x_kind`` / ``x_source`` /
``x_available`` / ``x_status`` but no entitlement or price fields. So cost is only
known for routes whose name marks them free; everything else is "unknown" and,
while AutoTeach spending is $0, not selectable.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .gateway import (
    LOCAL_DEFAULT_BASE,
    GatewayConfig,
    GatewayError,
    OllaBridgeClient,
    is_loopback,
)

ROUTES = ("none", "ollabridge_local", "ollabridge_cloud")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,127}$")
DEFAULTS = {"route": "none", "local_model": "", "cloud_model": ""}


def _path(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "teacher.json"


def load_prefs(data_root: Path) -> Dict[str, str]:
    try:
        raw = json.loads(_path(data_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULTS)
    out = dict(DEFAULTS)
    if raw.get("route") in ROUTES:
        out["route"] = raw["route"]
    for k in ("local_model", "cloud_model"):
        v = raw.get(k)
        if isinstance(v, str) and (v == "" or _MODEL.match(v)):
            out[k] = v
    return out


def save_prefs(
    data_root: Path, route: str, local_model: str, cloud_model: str
) -> Dict[str, str]:
    if route not in ROUTES:
        raise ValueError(f"teacher must be one of {', '.join(ROUTES)}")
    for name, v in (("local model", local_model), ("cloud model", cloud_model)):
        if v and not _MODEL.match(v):
            raise ValueError(f"{name} id has characters that are not allowed")
    prefs = {
        "route": route,
        "local_model": local_model or "",
        "cloud_model": cloud_model or "",
    }
    p = _path(data_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(prefs, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return prefs


def local_endpoint() -> Dict[str, Any]:
    """The configured OllaBridge Local endpoint (read-only here)."""
    env = os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_URL")
    base = env or LOCAL_DEFAULT_BASE
    return {
        "base_url": base,
        "source": "environment" if env else "default",
        "loopback": is_loopback(base),
    }


def local_models(transport=None) -> List[Dict[str, Any]]:
    """Models the local OllaBridge endpoint lists (vision support is NOT known yet)."""
    ep = local_endpoint()
    cfg = GatewayConfig(
        route="local",
        base_url=ep["base_url"],
        model="discovery",  # placeholder: /models needs no model, validate() needs one
        api_key=os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_KEY", ""),
        max_requests=1,
    )
    client = OllaBridgeClient(cfg, transport=transport)
    try:
        listed = client.list_models()
    except OSError as e:  # connection refused, timeout: nothing is listening
        raise GatewayError("gateway_unavailable", str(e)) from e
    out = []
    for m in listed:
        mid = m.get("id")
        if isinstance(mid, str) and _MODEL.match(mid):
            out.append(
                {
                    "id": mid,
                    "name": str(m.get("display_name") or mid)[:80],
                    "kind": str(m.get("x_kind") or "model"),
                    "vision": "not tested",
                }
            )
    return out


def annotate_cloud(
    models: List[Dict[str, Any]], max_cost_usd: float = 0.0
) -> List[Dict[str, Any]]:
    """Add 'selectable' + a plain reason under the current spending policy."""
    out = []
    for m in models:
        m = dict(m)
        if m.get("available") is False:
            m["selectable"], m["reason"] = False, "Not available right now"
        elif m.get("cost") == "free":
            m["selectable"], m["reason"] = True, ""
        elif max_cost_usd <= 0:
            m["selectable"] = False
            m["reason"] = (
                "May use paid providers: not allowed while spending is $0"
                if m.get("cost") == "may_cost"
                else "Cost not reported by OllaBridge: not allowed while spending is $0"
            )
        else:
            m["selectable"], m["reason"] = True, ""
        out.append(m)
    return out


def describe_error(e: Exception) -> str:
    if isinstance(e, GatewayError):
        hints = {
            "gateway_unavailable": "OllaBridge Local is not answering. Is it running?",
            "models_unavailable": "OllaBridge Local answered, but did not list models.",
            "egress_denied": "The local endpoint must be on this PC (localhost).",
            "unauthorized": "OllaBridge Local refused the key.",
        }
        return hints.get(e.code, str(e))
    return str(e)


def safe_model(v: Optional[str]) -> str:
    return v if isinstance(v, str) and _MODEL.match(v) else ""
