"""Admin approval of shared models: Ed25519 signatures (RFC 8032), no extra dependency.

A model approved by the BOT-MMORPG-AI admin carries ``approval.json``::

    {"model_id": ..., "repo_id": ..., "weights_sha256": ..., "manifest_sha256": ...,
     "approved_at": ..., "key_id": ..., "signature": "<hex>"}

The signature covers the canonical JSON of every other field. The app trusts only
the public keys listed in ``TRUSTED_KEYS``; the matching private key stays with
the admin. A model is shown as approved only when the signature verifies, the key
is trusted and both hashes match the files that were downloaded. Anything else is
"community" (still usable, clearly marked).

The Ed25519 code follows the RFC 8032 reference implementation; it is slow-ish
pure Python (milliseconds per signature), which is fine for a few model files.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Dict, Optional

# key_id -> hex public key. Add the admin's public key here (never the private key).
TRUSTED_KEYS: Dict[str, str] = {}

SIGNED_FIELDS = (
    "model_id",
    "repo_id",
    "weights_sha256",
    "manifest_sha256",
    "approved_at",
    "key_id",
)

# ---- Ed25519 (RFC 8032, section 6) ------------------------------------------------
_p = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _H(m: bytes) -> bytes:
    return hashlib.sha512(m).digest()


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p != 0:
        x = (x * _I) % _p
    if x % 2 != 0:
        x = _p - x
    return x


_By = 4 * pow(5, _p - 2, _p) % _p
_B = (_xrecover(_By), _By, 1, _xrecover(_By) * _By % _p)


def _add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C = 2 * P[3] * Q[3] * _d % _p
    D = 2 * P[2] * Q[2] % _p
    E, F, G, Hh = B - A, D - C, D + C, B + A
    return (E * F % _p, G * Hh % _p, F * G % _p, E * Hh % _p)


def _mul(s: int, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _equal(P, Q) -> bool:
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (
        P[1] * Q[2] - Q[1] * P[2]
    ) % _p == 0


def _compress(P) -> bytes:
    zinv = pow(P[2], _p - 2, _p)
    x, y = P[0] * zinv % _p, P[1] * zinv % _p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _decompress(s: bytes):
    if len(s) != 32:
        raise ValueError("bad point")
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    if y >= _p:
        raise ValueError("bad point")
    x = _xrecover(y)
    if (x * x * _d * y * y - (y * y - 1 - x * x)) % _p != 0 and (
        (-x * x + y * y - 1 - _d * x * x * y * y) % _p
    ) != 0:
        raise ValueError("not on curve")
    if (x & 1) != sign:
        x = _p - x
    return (x, y, 1, x * y % _p)


def _secret_expand(secret: bytes):
    h = _H(secret)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def public_key(secret: bytes) -> bytes:
    a, _ = _secret_expand(secret)
    return _compress(_mul(a, _B))


def sign(secret: bytes, msg: bytes) -> bytes:
    a, prefix = _secret_expand(secret)
    A = _compress(_mul(a, _B))
    r = int.from_bytes(_H(prefix + msg), "little") % _L
    R = _compress(_mul(r, _B))
    h = int.from_bytes(_H(R + A + msg), "little") % _L
    s = (r + h * a) % _L
    return R + int.to_bytes(s, 32, "little")


def verify(public: bytes, msg: bytes, signature: bytes) -> bool:
    try:
        if len(public) != 32 or len(signature) != 64:
            return False
        A = _decompress(public)
        R = _decompress(signature[:32])
        s = int.from_bytes(signature[32:], "little")
        if s >= _L:
            return False
        h = int.from_bytes(_H(signature[:32] + public + msg), "little") % _L
        return _equal(_mul(s, _B), _add(R, _mul(h, A)))
    except (ValueError, TypeError):
        return False


# ---- model approvals ----------------------------------------------------------------
def _canonical(payload: Dict[str, Any]) -> bytes:
    return json.dumps(
        {k: payload[k] for k in SIGNED_FIELDS}, sort_keys=True, separators=(",", ":")
    ).encode()


def key_id(public: bytes) -> str:
    return "bmai-" + hashlib.sha256(public).hexdigest()[:16]


def make_approval(secret: bytes, repo_id: str, manifest_bytes: bytes) -> Dict[str, Any]:
    """Admin side (devtools): sign one model. Never ships the secret."""
    man = json.loads(manifest_bytes.decode("utf-8"))
    pub = public_key(secret)
    payload = {
        "model_id": str(man["model_id"]),
        "repo_id": repo_id,
        "weights_sha256": str(man["weights_sha256"]),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "approved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "key_id": key_id(pub),
    }
    payload["signature"] = sign(secret, _canonical(payload)).hex()
    return payload


def check_approval(
    approval: Optional[Dict[str, Any]],
    repo_id: str,
    manifest_bytes: bytes,
    weights_sha256: str,
    trusted: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Return {"approved": bool, "reason": str, "key_id"?, "approved_at"?}."""
    keys = TRUSTED_KEYS if trusted is None else trusted
    if not approval:
        return {
            "approved": False,
            "reason": "community model (not signed by the admin)",
        }
    try:
        if any(
            not isinstance(approval.get(k), str) for k in SIGNED_FIELDS + ("signature",)
        ):
            return {"approved": False, "reason": "approval file is incomplete"}
        pub_hex = keys.get(approval["key_id"])
        if not pub_hex:
            return {
                "approved": False,
                "reason": "signed with a key this app does not trust",
            }
        if approval["repo_id"] != repo_id:
            return {"approved": False, "reason": "approval belongs to another model"}
        if approval["manifest_sha256"] != hashlib.sha256(manifest_bytes).hexdigest():
            return {
                "approved": False,
                "reason": "model description changed after approval",
            }
        if approval["weights_sha256"] != weights_sha256:
            return {"approved": False, "reason": "model weights changed after approval"}
        if not verify(
            bytes.fromhex(pub_hex),
            _canonical(approval),
            bytes.fromhex(approval["signature"]),
        ):
            return {"approved": False, "reason": "signature does not match"}
    except ValueError:
        return {"approved": False, "reason": "approval file is damaged"}
    return {
        "approved": True,
        "reason": "",
        "key_id": approval["key_id"],
        "approved_at": approval["approved_at"],
    }
