"""Optional "Sign in with OllaBridge" for the Premium tab.

Nothing in BOT-MMORPG-AI needs this: recording, training, the simulator
teacher, evaluation and export all work offline without an account. Signing in
only adds OllaBridge Cloud features: an OllaBridge Cloud teacher with no
environment variables to set, and the account's model list.

Device-code flow, as in GamePilot: ``POST /device/start`` gives a code the user
approves on app.ollabridge.com; ``POST /device/poll`` then returns a device
token. The token is stored in ``~/.config/botmmo/pair.json`` (mode 0600),
the file the Claude Code connector already reads, and never leaves the
sidecar: the UI only learns whether this PC is signed in. Environment
variables (``BOTMMO_OLLABRIDGE_CLOUD_KEY``/``_URL``) still take precedence.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional

from .gateway import USER_AGENT, GatewayError, Transport, _urllib_transport

OLLABRIDGE_URL = "https://app.ollabridge.com"
CLOUD_API = OLLABRIDGE_URL + "/v1"
# Routes that may fall back to paid providers if the account allows it.
_MAY_COST = ("homepilot-auto", "homepilot-vision", "cheap-reasoning", "grok-best")
# Routes that read an image correctly in live checks (GamePilot and this repo).
VISION_CHECKED = ("free-fast", "free-best", "homepilot-vision")

_pending: Dict[str, Any] = {}
_lock = threading.Lock()


def pair_file() -> Path:
    env = os.environ.get("BOTMMO_PAIR_FILE")
    return Path(env) if env else Path.home() / ".config" / "botmmo" / "pair.json"


def _read() -> Dict[str, Any]:
    try:
        data = json.loads(pair_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def paired_token() -> str:
    token = _read().get("device_token")
    return token if isinstance(token, str) else ""


def cloud_key() -> str:
    """OllaBridge Cloud key: the environment variable, else this PC's sign-in."""
    return os.environ.get("BOTMMO_OLLABRIDGE_CLOUD_KEY", "").strip() or paired_token()


def cloud_base_url() -> str:
    return os.environ.get("BOTMMO_OLLABRIDGE_CLOUD_URL", "").strip() or CLOUD_API


def status() -> Dict[str, Any]:
    data = _read()
    signed = bool(data.get("device_token"))
    return {
        "optional": True,
        "signed_in": signed,
        "env_key": bool(os.environ.get("BOTMMO_OLLABRIDGE_CLOUD_KEY", "").strip()),
        "device_id": data.get("device_id") if signed else None,
        "since": data.get("paired_at") if signed else None,
        "server": OLLABRIDGE_URL,
    }


def _save(token: str, device_id: Optional[str]) -> None:
    path = pair_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "server": OLLABRIDGE_URL,
        "device_token": token,
        "device_id": device_id,
        "paired_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "client": "BOT-MMORPG-AI",
    }
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(record, fh)
    os.replace(str(tmp), str(path))


def _post(send: Transport, path: str, payload: Optional[Dict[str, Any]]):
    headers = {
        "User-Agent": USER_AGENT,  # the hosted gateway refuses Python's default
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = json.dumps(payload if payload is not None else {}).encode()
    code, raw = send("POST", OLLABRIDGE_URL + path, headers, body, 30.0)
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        data = {}
    return code, data if isinstance(data, dict) else {}


def pair_with_code(code: str, transport: Optional[Transport] = None) -> Dict[str, Any]:
    """The simple way: app.ollabridge.com's "Pair a device" shows a code such as ``APGB-5775``; the player
    pastes it here and Cloud's one-step ``POST /device/pair-simple`` returns the device token (as in GamePilot)."""
    raw = "".join(ch for ch in str(code or "") if ch.isalnum()).upper()
    if len(raw) != 8:
        raise GatewayError(
            "bad_pairing_code",
            "a pairing code has 8 letters and digits, like APGB-5775",
        )
    send = transport or _urllib_transport(bypass_proxy=False)
    payload = {
        "code": raw,
        "label": "BOT-MMORPG-AI",
        "client": {"name": "BOT-MMORPG-AI", "version": "1.0"},
    }
    status_code, data = _post(send, "/device/pair-simple", payload)
    token = data.get("device_token")
    if status_code != 200 or data.get("status") != "ok" or not token:
        msg = data.get("error") or data.get("detail") or f"HTTP {status_code}"
        raise GatewayError(
            "pairing_failed", f"OllaBridge Cloud did not accept the code: {msg}"
        )
    _save(str(token), data.get("device_id"))
    with _lock:
        _pending.clear()
    return status()


def start_signin(transport: Optional[Transport] = None) -> Dict[str, Any]:
    send = transport or _urllib_transport(bypass_proxy=False)
    code, data = _post(send, "/device/start", None)
    user_code, device_code = data.get("user_code"), data.get("device_code")
    if code != 200 or not user_code or not device_code:
        raise GatewayError(
            "signin_failed", f"OllaBridge Cloud could not start a sign-in (HTTP {code})"
        )
    expires_in = int(data.get("expires_in") or 600)
    url = str(data.get("verification_url") or "")
    if not url.startswith(OLLABRIDGE_URL + "/"):
        url = OLLABRIDGE_URL + "/link"  # only ever OllaBridge's own site
    with _lock:
        _pending.clear()
        _pending.update(
            device_code=device_code,
            user_code=user_code,
            expires_at=time.time() + expires_in,
        )
    return {
        "state": "pending",
        "user_code": user_code,
        "verification_url": url + "?code=" + urllib.parse.quote(user_code),
        "expires_in": expires_in,
    }


def cancel_signin() -> None:
    with _lock:
        _pending.clear()


def poll_signin(transport: Optional[Transport] = None) -> Dict[str, Any]:
    with _lock:
        pending = dict(_pending)
    if not pending:
        return dict(state="none", **status())
    if time.time() > pending["expires_at"]:
        cancel_signin()
        return {"state": "expired"}
    send = transport or _urllib_transport(bypass_proxy=False)
    code, data = _post(send, "/device/poll", {"device_code": pending["device_code"]})
    state = data.get("status")
    if code == 404 or state == "expired":
        cancel_signin()
        return {"state": "expired"}
    if code != 200:
        return {"state": "pending", "user_code": pending["user_code"], "retrying": True}
    if state == "approved":
        cancel_signin()
        if not data.get("device_token"):
            raise GatewayError(
                "signin_failed",
                "OllaBridge approved the sign-in but sent no key; press Sign in again "
                "and approve on the page that opens",
            )
        _save(data["device_token"], data.get("device_id"))
        return dict(state="approved", **status())
    return {"state": "pending", "user_code": pending["user_code"]}


def sign_out() -> Dict[str, Any]:
    cancel_signin()
    try:
        pair_file().unlink()
    except FileNotFoundError:
        pass
    return status()


def models(transport: Optional[Transport] = None) -> Dict[str, Any]:
    """The signed-in account's OllaBridge Cloud models, for the teacher picker."""
    key = cloud_key()
    if not key:
        raise GatewayError(
            "not_signed_in", "sign in to OllaBridge Cloud first (optional)"
        )
    send = transport or _urllib_transport(bypass_proxy=False)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Authorization": "Bearer " + key,
    }
    code, raw = send(
        "GET", cloud_base_url().rstrip("/") + "/models", headers, None, 30.0
    )
    if code in (401, 403):
        raise GatewayError(
            "not_signed_in",
            "OllaBridge Cloud no longer accepts this sign-in; sign in again",
        )
    if code != 200:
        raise GatewayError(
            "gateway_unavailable", f"OllaBridge Cloud answered HTTP {code}"
        )
    try:
        items = json.loads(raw.decode("utf-8")).get("data") or []
    except (ValueError, AttributeError):
        items = []
    out = []
    for m in items:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        mid = str(m["id"])
        out.append(
            {
                "id": mid,
                "name": m.get("display_name") or mid,
                "description": m.get("description") or "",
                "status": m.get("x_status"),
                "cost": "free"
                if (mid.startswith("free-") or mid.endswith("-free"))
                else ("may_cost" if mid in _MAY_COST else "unknown"),
                "vision_checked": mid in VISION_CHECKED,
                # As reported by OllaBridge Cloud (no entitlement or price fields).
                "kind": str(m.get("x_kind") or "model"),
                "source": str(m.get("x_source") or ""),
                "available": m.get("x_available") is not False,
                "candidates": m.get("x_candidate_count"),
            }
        )
    rank = {"free-fast": 0, "free-best": 1, "homepilot-vision": 2}
    out.sort(key=lambda x: (rank.get(x["id"], 9), x["cost"] != "free", x["id"]))
    recommended = "free-fast" if any(x["id"] == "free-fast" for x in out) else None
    return {"models": out, "recommended": recommended}
