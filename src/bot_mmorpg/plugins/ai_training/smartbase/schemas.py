"""Smart Base identifiers, references and manifests (validation only)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

LICENSE = "apache-2.0"
AUTHOR = "Ruslan Magana Vsevolodovna (ruslanmv.com)"
KIND = "smartbase"
MANIFEST = "base_manifest.json"
WEIGHTS = "backbone.safetensors"
MAX_WEIGHTS_BYTES = 200 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024

FAMILIES = ("racing", "flying", "rpg", "openworld", "shooter", "universal")
# AutoTeach architecture -> base network name (the part after the family)
NETWORKS = {"mobilenet_v3": "mobilenet", "efficientnet_simple": "efficientnet"}
_ID = re.compile(
    r"^smartbase-(%s)-(%s)$" % ("|".join(FAMILIES), "|".join(NETWORKS.values()))
)
_VERSION = re.compile(r"^v[1-9][0-9]{0,3}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_REV = re.compile(r"^[0-9a-f]{7,40}$|^local$")
REF_KEYS = ("id", "version", "weights_sha256", "manifest_sha256", "revision")


class BaseRefError(ValueError):
    pass


def parse_id(base_id: str) -> Optional[tuple]:
    m = _ID.match(base_id or "")
    return (m.group(1), m.group(2)) if m else None


def validate_ref(ref: Any, architecture: Optional[str] = None) -> List[str]:
    """Errors for a plan's base_model reference ([] when valid)."""
    if not isinstance(ref, dict):
        return ["base_model must be an object"]
    e: List[str] = []
    extra = sorted(set(ref) - set(REF_KEYS))
    if extra:
        e.append(f"base_model has unknown keys {extra}")
    missing = [k for k in REF_KEYS if k not in ref]
    if missing:
        e.append(f"base_model is missing {missing}")
        return e
    parsed = parse_id(ref["id"]) if isinstance(ref["id"], str) else None
    if parsed is None:
        e.append("base_model.id must look like smartbase-<family>-<network>")
    elif architecture and NETWORKS.get(architecture) != parsed[1]:
        e.append(f"base_model {ref['id']} does not fit architecture {architecture}")
    if not (isinstance(ref["version"], str) and _VERSION.match(ref["version"])):
        e.append("base_model.version must look like v1, v2, ...")
    for k in ("weights_sha256", "manifest_sha256"):
        if not (isinstance(ref[k], str) and _SHA.match(ref[k])):
            e.append(f"base_model.{k} must be a 64-character hex SHA-256")
    if not (isinstance(ref["revision"], str) and _REV.match(ref["revision"])):
        e.append("base_model.revision must be a commit hash or 'local'")
    return e


def validate_manifest(man: Any) -> List[str]:
    if not isinstance(man, dict):
        return ["manifest must be an object"]
    e: List[str] = []
    if man.get("kind") != KIND:
        e.append("manifest kind must be 'smartbase'")
    if parse_id(man.get("id", "")) is None:
        e.append("manifest id must look like smartbase-<family>-<network>")
    if man.get("architecture") not in NETWORKS:
        e.append(f"manifest architecture must be one of {tuple(NETWORKS)}")
    elif (
        parse_id(man.get("id", ""))
        and NETWORKS[man["architecture"]] != parse_id(man["id"])[1]
    ):
        e.append("manifest id and architecture disagree")
    if not (isinstance(man.get("version"), str) and _VERSION.match(man["version"])):
        e.append("manifest version must look like v1, v2, ...")
    if not (
        isinstance(man.get("weights_sha256"), str) and _SHA.match(man["weights_sha256"])
    ):
        e.append("manifest weights_sha256 must be a SHA-256")
    tensors = man.get("tensors")
    if not isinstance(tensors, dict) or not tensors:
        e.append("manifest tensors must list every tensor name and shape")
    pre = man.get("preprocessing") or {}
    if (
        pre.get("scale") != "x/255"
        or pre.get("layout") != "NCHW"
        or pre.get("color") != "RGB"
    ):
        e.append("manifest preprocessing must be RGB, x/255, NCHW")
    if man.get("license") != LICENSE:
        e.append(f"manifest license must be {LICENSE}")
    if not isinstance(man.get("sources"), list):
        e.append("manifest sources must list the games it learned from")
    return e


def ref_from_manifest(
    man: Dict[str, Any], manifest_sha256: str, revision: str = "local"
) -> Dict[str, str]:
    return {
        "id": man["id"],
        "version": man["version"],
        "weights_sha256": man["weights_sha256"],
        "manifest_sha256": manifest_sha256,
        "revision": revision,
    }
