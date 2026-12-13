"""Local, immutable store of verified Smart Bases: <premium root>/smartbases/<id>/<version>/.

A version folder, once written, is never changed or replaced; a different file under
the same id and version is refused.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from . import tensors as tf
from .schemas import (
    AUTHOR,
    KIND,
    LICENSE,
    MANIFEST,
    MAX_MANIFEST_BYTES,
    MAX_WEIGHTS_BYTES,
    NETWORKS,
    WEIGHTS,
    BaseRefError,
    parse_id,
    ref_from_manifest,
    validate_manifest,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cache_root(premium_root: Path) -> Path:
    return Path(premium_root) / "smartbases"


def write_base(
    features: Dict[str, Any],
    out_dir: Path,
    *,
    family: str,
    architecture: str,
    version: str,
    sources: List[Dict[str, Any]],
    input_shape: List[int],
    benchmark: Optional[Dict[str, Any]] = None,
    parent: Optional[str] = None,
) -> Dict[str, str]:
    """Write backbone.safetensors + base_manifest.json for a feature state dict."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    arrays = {
        k: (v.detach().cpu().numpy() if hasattr(v, "detach") else np.asarray(v))
        for k, v in features.items()
    }
    base_id = f"smartbase-{family}-{NETWORKS[architecture]}"
    tf.save(arrays, out_dir / WEIGHTS, {"format": "pt", "kind": KIND, "id": base_id})
    man = {
        "kind": KIND,
        "id": base_id,
        "family": family,
        "architecture": architecture,
        "version": version,
        "parent_version": parent,
        "weights_sha256": sha256_file(out_dir / WEIGHTS),
        "tensors": {
            k: [str(a.dtype), list(a.shape)] for k, a in sorted(arrays.items())
        },
        "preprocessing": {
            "input_shape": list(input_shape),
            "color": "RGB",
            "scale": "x/255",
            "layout": "NCHW",
        },
        "license": LICENSE,
        "author": AUTHOR,
        "sources": sources,
        "benchmark": benchmark or {},
        "use": "training start only; never used for predictions",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    errs = validate_manifest(man)
    if errs:
        raise BaseRefError("; ".join(errs))
    (out_dir / MANIFEST).write_text(
        json.dumps(man, indent=1, sort_keys=True), encoding="utf-8"
    )
    return ref_from_manifest(man, sha256_file(out_dir / MANIFEST))


def read_checked(folder: Path) -> Dict[str, Any]:
    """Manifest of a base folder after checking sizes, schema and the weights hash."""
    folder = Path(folder)
    mp, wp = folder / MANIFEST, folder / WEIGHTS
    if not (mp.is_file() and wp.is_file()):
        raise BaseRefError(f"{folder.name}: {MANIFEST} and {WEIGHTS} are both required")
    if mp.stat().st_size > MAX_MANIFEST_BYTES or wp.stat().st_size > MAX_WEIGHTS_BYTES:
        raise BaseRefError("base files are larger than allowed")
    try:
        man = json.loads(mp.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise BaseRefError("base manifest is not valid JSON") from e
    errs = validate_manifest(man)
    if errs:
        raise BaseRefError("; ".join(errs))
    if sha256_file(wp) != man["weights_sha256"]:
        raise BaseRefError("base weights do not match the manifest hash")
    return man


def install(src: Path, premium_root: Path, revision: str = "local") -> Dict[str, str]:
    """Copy a verified base into the cache (never overwrites a different file)."""
    man = read_checked(src)
    dest = cache_root(premium_root) / man["id"] / man["version"]
    msha = sha256_file(Path(src) / MANIFEST)
    if dest.exists():
        if (dest / MANIFEST).is_file() and sha256_file(dest / MANIFEST) == msha:
            return ref_from_manifest(man, msha, revision)
        raise BaseRefError(
            f"{man['id']} {man['version']} is already installed with different files; "
            "a new version needs a new version number"
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=dest.parent))
    try:
        for name in (MANIFEST, WEIGHTS):
            shutil.copyfile(Path(src) / name, tmp / name)
        read_checked(tmp)
        tmp.rename(dest)  # atomic: the version appears complete or not at all
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    return ref_from_manifest(man, msha, revision)


def list_bases(premium_root: Path) -> List[Dict[str, Any]]:
    """Every verified base in the cache; broken folders are reported, not used."""
    out = []
    root = cache_root(premium_root)
    if not root.is_dir():
        return out
    for folder in sorted(root.glob("smartbase-*/v*")):
        if parse_id(folder.parent.name) is None:
            continue
        try:
            man = read_checked(folder)
        except BaseRefError as e:
            out.append(
                {"folder": f"{folder.parent.name}/{folder.name}", "error": str(e)}
            )
            continue
        out.append(
            {
                "ref": ref_from_manifest(man, sha256_file(folder / MANIFEST)),
                "family": man["family"],
                "architecture": man["architecture"],
                "sources": [s.get("game") for s in man["sources"]],
                "benchmark": man.get("benchmark") or {},
                "license": man["license"],
                "author": man["author"],
            }
        )
    return out
