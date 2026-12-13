"""OllaBridge Local / Cloud teacher client with a verified vision contract.

Contract (read from source, not assumed):

- ollabridge ``src/ollabridge/api/main.py`` at 6a49b4f:
  ``GET /v1/models`` entries carry ``source`` in
  {ollama, homepilot, relay, direct_endpoint, open_webui, byok:<name>};
  ``POST /v1/chat/completions`` accepts OpenAI ``image_url`` parts and answers
  **501** ``{"error": {"type": "unsupported_capability",
  "param": "messages.content.image_url"}}`` when the chosen route cannot carry
  images. Auth: ``X-API-Key`` or ``Authorization: Bearer``.
- ollabridge-cloud ``gateway/routes/v1_chat.py`` at 4c7e6af: same route;
  **503** ``provider_unavailable`` when real inference fails (never a 200
  with invented text); **400** on unknown alias.

Policy enforced here, client side:

- ``local`` route: base URL must be loopback, and the model's ``source`` must
  be ``ollama``. A loopback URL alone is *not* proof of local inference:
  ``relay``, ``byok:*``, ``open_webui`` and ``direct_endpoint`` may leave the
  machine, so they are refused in local-only mode. HTTP proxies are bypassed.
- ``cloud`` route: needs explicit consent, HTTPS (unless loopback), an
  explicit model, and a request budget. Spend must be pre-approved; the plan
  schema currently pins ``max_cost_usd`` to 0.
- A 200 answer that names a different ``model`` than requested is treated as
  a silent substitution and refused.
- Model output is untrusted data: only validated JSON fields are used.
- Raw images and prompts are never logged; only sizes and hashes.

Known gap (to raise on ollabridge PR #54): chat responses do not expose the
serving route/fallback, so the client cannot prove per-request that no
provider fallback happened; it relies on the preflight ``source`` check.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np

LOCAL_DEFAULT_BASE = "http://localhost:11435/v1"
LOCAL_SOURCES = frozenset({"ollama"})

Transport = Callable[
    [str, str, Dict[str, str], Optional[bytes], float], Tuple[int, bytes]
]


class GatewayError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class BudgetExceeded(GatewayError):
    def __init__(self, message: str = "teacher request budget exhausted"):
        super().__init__("budget_exceeded", message)


def is_loopback(base_url: str) -> bool:
    host = urllib.parse.urlparse(base_url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _urllib_transport(bypass_proxy: bool) -> Transport:
    handlers = [urllib.request.ProxyHandler({})] if bypass_proxy else []
    opener = urllib.request.build_opener(*handlers)

    def send(method, url, headers, body, timeout):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read(4 * 1024 * 1024)
        except urllib.error.HTTPError as e:
            return e.code, e.read(64 * 1024)

    return send


def png_bytes(img: np.ndarray) -> bytes:
    """Minimal PNG encoder (RGB uint8), no extra dependency."""
    img = np.ascontiguousarray(img, dtype=np.uint8)
    h, w, _ = img.shape
    raw = b"".join(b"\x00" + img[r].tobytes() for r in range(h))

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def synthetic_probe_image(color: str = "red", size: int = 32) -> np.ndarray:
    rgb = {"red": (220, 20, 20), "green": (20, 200, 40), "blue": (30, 60, 220)}[color]
    img = np.zeros((size, size, 3), np.uint8)
    img[:] = rgb
    return img


def extract_json(text: str) -> dict[str, Any] | None:
    """Parse the first JSON object in a model reply. Returns None if absent."""
    if not isinstance(text, str):
        return None
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, min(len(text), start + 8192)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1])
                        return obj if isinstance(obj, dict) else None
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None


@dataclass
class GatewayConfig:
    route: str  # "local" | "cloud"
    base_url: str = LOCAL_DEFAULT_BASE
    model: str = ""
    api_key: str = field(default="", repr=False)
    cloud_consent: bool = False
    max_requests: int = 10
    max_image_bytes: int = 256 * 1024
    timeout_s: float = 30.0

    def validate(self) -> None:
        if self.route not in ("local", "cloud"):
            raise GatewayError("bad_route", "route must be 'local' or 'cloud'")
        u = urllib.parse.urlparse(self.base_url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise GatewayError("bad_url", "base_url must be http(s)://host[:port]/v1")
        if u.username or u.password:
            raise GatewayError(
                "bad_url", "credentials must not be embedded in base_url"
            )
        if not self.model:
            raise GatewayError(
                "no_model", "an explicit model is required (no implicit default)"
            )
        if self.route == "local" and not is_loopback(self.base_url):
            raise GatewayError(
                "egress_denied", "local-only route requires a loopback base_url"
            )
        if self.route == "cloud":
            if not self.cloud_consent:
                raise GatewayError(
                    "consent_required", "cloud route needs explicit consent"
                )
            if u.scheme != "https" and not is_loopback(self.base_url):
                raise GatewayError("insecure_url", "cloud route requires https")
        if not (1 <= int(self.max_requests) <= 500):
            raise GatewayError("bad_budget", "max_requests must be in [1, 500]")


@dataclass
class PreflightResult:
    ok: bool
    route: str
    model: str
    model_listed: bool = False
    model_source: str | None = None
    local_inference_evidence: bool = False
    image_input: str = "unknown"  # verified | unsupported | unverified | unknown
    model_kind: str | None = None  # "route" for a Cloud route alias
    served_model: str | None = None  # upstream that answered the probe
    blockers: list[str] = field(default_factory=list)
    requests_used: int = 0

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


USER_AGENT = "bot-mmorpg-ai-autoteach/0.1"


class OllaBridgeClient:
    def __init__(self, config: GatewayConfig, transport: Transport | None = None):
        config.validate()
        self.cfg = config
        self._send = transport or _urllib_transport(
            bypass_proxy=config.route == "local"
        )
        self.requests_used = 0
        self.audit: list[dict[str, Any]] = []  # sizes/hashes only, never content
        # Set by list_models(): "route" when the requested id is a published
        # route alias (OllaBridge Cloud `x_kind: route`), which resolves to a
        # concrete upstream model per request. Unknown means strict.
        self.model_kind: str | None = None
        self.last_served_model: str | None = None

    # ---- low level -------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        # An explicit User-Agent is required: the hosted gateway sits behind
        # Cloudflare, which answers Python's default "Python-urllib/x.y" with
        # 403 "error code: 1010" before the request reaches OllaBridge.
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if self.cfg.api_key:
            h["Authorization"] = f"Bearer {self.cfg.api_key}"
        return h

    def _call(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        if self.requests_used >= self.cfg.max_requests:
            raise BudgetExceeded()
        self.requests_used += 1
        body = json.dumps(payload).encode() if payload is not None else None
        url = self.cfg.base_url.rstrip("/") + path
        status, raw = self._send(method, url, self._headers(), body, self.cfg.timeout_s)
        self.audit.append(
            {
                "method": method,
                "path": path,
                "status": status,
                "request_bytes": len(body or b""),
                "request_sha256": hashlib.sha256(body or b"").hexdigest()[:16],
                "response_bytes": len(raw or b""),
            }
        )
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = None
        return status, data

    @staticmethod
    def _error_type(data: Any) -> str:
        if isinstance(data, dict):
            det = data.get("detail", data)
            if isinstance(det, dict):
                err = det.get("error", det)
                if isinstance(err, dict):
                    return str(err.get("type", ""))
        return ""

    # ---- contract --------------------------------------------------------
    def list_models(self) -> list[dict[str, Any]]:
        status, data = self._call("GET", "/models")
        if status == 401:
            raise GatewayError("unauthorized", "gateway rejected the credentials")
        if status == 403:
            raise GatewayError(
                "forbidden", "gateway or its edge refused the request (403)"
            )
        if (
            status != 200
            or not isinstance(data, dict)
            or not isinstance(data.get("data"), list)
        ):
            raise GatewayError("models_unavailable", f"GET /models returned {status}")
        models = [m for m in data["data"] if isinstance(m, dict)]
        entry = next((m for m in models if m.get("id") == self.cfg.model), None)
        if entry is not None:
            self.model_kind = str(entry.get("x_kind") or entry.get("kind") or "model")
        return models

    def chat(self, messages: list[dict[str, Any]], max_tokens: int = 200) -> str:
        payload = {
            "model": self.cfg.model,
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": 0,
        }
        status, data = self._call("POST", "/chat/completions", payload)
        etype = self._error_type(data)
        if status == 501 or etype == "unsupported_capability":
            raise GatewayError(
                "unsupported_capability", "route cannot carry this input (e.g. images)"
            )
        if status == 503 or etype == "provider_unavailable":
            raise GatewayError(
                "provider_unavailable", "gateway reports inference unavailable"
            )
        if status == 401:
            raise GatewayError("unauthorized", "gateway rejected the credentials")
        if status == 403:
            raise GatewayError(
                "forbidden", "gateway or its edge refused the request (403)"
            )
        if status != 200 or not isinstance(data, dict):
            raise GatewayError("bad_response", f"chat returned {status}")
        served = data.get("model")
        self.last_served_model = str(served) if served else None
        if self.audit:
            self.audit[-1]["served_model"] = self.last_served_model
        if served and served != self.cfg.model and self.model_kind != "route":
            # A concrete model must never be silently swapped. A listed route
            # alias is *expected* to resolve to an upstream model; that model
            # is recorded above so evidence names what actually answered.
            raise GatewayError(
                "model_substituted", f"requested {self.cfg.model!r}, served {served!r}"
            )
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise GatewayError("bad_response", "no choices[0].message.content") from e
        if isinstance(content, list):  # some upstreams return parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return str(content)[:8000]

    def image_message(self, prompt: str, image: np.ndarray) -> list[dict[str, Any]]:
        png = png_bytes(image)
        if len(png) > self.cfg.max_image_bytes:
            raise GatewayError("payload_too_large", "frame exceeds max_image_bytes")
        uri = "data:image/png;base64," + base64.b64encode(png).decode()
        return [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": uri}},
                ],
            }
        ]

    def preflight(self) -> PreflightResult:
        res = PreflightResult(ok=False, route=self.cfg.route, model=self.cfg.model)
        try:
            models = self.list_models()
        except GatewayError as e:
            res.blockers.append(str(e))
            res.requests_used = self.requests_used
            return res
        entry = next((m for m in models if m.get("id") == self.cfg.model), None)
        res.model_listed = entry is not None
        res.model_kind = self.model_kind
        if entry is None:
            res.blockers.append(
                f"model {self.cfg.model!r} is not listed by the gateway"
            )
        else:
            # OllaBridge Local lists `source`; OllaBridge Cloud lists `x_source`.
            res.model_source = (
                str(entry.get("source") or entry.get("x_source") or "") or None
            )
            res.local_inference_evidence = res.model_source in LOCAL_SOURCES
            if self.cfg.route == "local" and not res.local_inference_evidence:
                res.blockers.append(
                    f"local-only: model source {res.model_source!r} is not local Ollama; refusing "
                    "(relay/BYOK/provider routes may leave this machine)"
                )
        if not res.blockers:
            try:
                reply = self.chat(
                    self.image_message(
                        'What is the dominant color of this image? Reply only with JSON {"color": "red"|"green"|"blue"}.',
                        synthetic_probe_image("red"),
                    ),
                    max_tokens=30,
                )
                res.served_model = self.last_served_model
                obj = extract_json(reply) or {}
                res.image_input = (
                    "verified"
                    if str(obj.get("color", "")).lower() == "red"
                    else "unverified"
                )
                if res.image_input != "verified":
                    res.blockers.append(
                        "model answered but did not read the synthetic image correctly"
                    )
            except BudgetExceeded as e:
                res.blockers.append(str(e))
            except GatewayError as e:
                if e.code == "unsupported_capability":
                    res.image_input = "unsupported"
                res.blockers.append(str(e))
        res.requests_used = self.requests_used
        res.ok = not res.blockers
        return res
