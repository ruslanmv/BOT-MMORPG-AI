"""Approved Smart Bases on Hugging Face, kept apart from playable models.

The list is ``approved-bases.json`` in the admin's dataset repo (today's app reads
only ``approved.json`` there, so it never sees bases). A base is downloaded from one
pinned revision, checked against both hashes on the list, and installed into the
immutable local cache. Training then runs offline.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Dict

from .. import store
from . import cache
from .schemas import (
    MANIFEST,
    MAX_MANIFEST_BYTES,
    MAX_WEIGHTS_BYTES,
    WEIGHTS,
    BaseRefError,
    parse_id,
)

LIST_URL = f"{store.HF_BASE}/datasets/ruslanmv/bot-mmorpg-ai-approved/resolve/main/approved-bases.json"
BASE_TAG = "bot-mmorpg-ai-base"  # never the playable-model tag
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/smartbase-[a-z]+-[a-z]+$")
_REV = re.compile(r"^[0-9a-f]{40}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")


def approved_bases(fetch=store._fetch) -> Dict[str, Dict[str, Any]]:
    """repo_id -> entry; {} when the list can't be read or (with a key) isn't signed."""
    from .. import signing

    try:
        data = store._json(fetch, LIST_URL)
    except store.StoreError:
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("bases"), list):
        return {}
    if signing.TRUSTED_KEYS:
        body = json.dumps(data["bases"], sort_keys=True, separators=(",", ":")).encode()
        pub = signing.TRUSTED_KEYS.get(str(data.get("key_id")))
        sig = data.get("signature")
        if not (
            isinstance(sig, str)
            and pub
            and signing.verify(bytes.fromhex(pub), body, bytes.fromhex(sig))
        ):
            return {}
    out = {}
    for e in data["bases"]:
        if (
            isinstance(e, dict)
            and _REPO.match(str(e.get("repo_id", "")))
            and parse_id(str(e.get("repo_id", "")).split("/")[-1])
            and _REV.match(str(e.get("revision", "")))
            and _SHA.match(str(e.get("weights_sha256", "")))
            and _SHA.match(str(e.get("manifest_sha256", "")))
        ):
            out[e["repo_id"]] = e
    return out


def install_approved(repo_id: str, premium_root, fetch=store._fetch) -> Dict[str, str]:
    """Download one approved base at its pinned revision, verify, install. Returns the ref."""
    entry = approved_bases(fetch).get(repo_id)
    if entry is None:
        raise BaseRefError(f"{repo_id} is not an approved Smart Base")
    rev = entry["revision"]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for name, limit in (
            (MANIFEST, MAX_MANIFEST_BYTES),
            (WEIGHTS, MAX_WEIGHTS_BYTES),
        ):
            data = fetch(f"{store.HF_BASE}/{repo_id}/resolve/{rev}/{name}", limit)
            (d / name).write_bytes(data)
        if (
            hashlib.sha256((d / MANIFEST).read_bytes()).hexdigest()
            != entry["manifest_sha256"]
        ):
            raise BaseRefError("downloaded manifest does not match the approved list")
        if cache.sha256_file(d / WEIGHTS) != entry["weights_sha256"]:
            raise BaseRefError("downloaded weights do not match the approved list")
        return cache.install(d, premium_root, revision=rev)
