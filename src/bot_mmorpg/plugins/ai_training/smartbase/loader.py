"""Load a pinned, verified Smart Base into a model's feature layers before training."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np

from . import tensors as tf
from .cache import cache_root, read_checked, sha256_file
from .schemas import MANIFEST, MAX_WEIGHTS_BYTES, WEIGHTS, BaseRefError, validate_ref


def load_verified_backbone(
    model: Any, ref: Dict[str, str], premium_root, architecture: str
) -> Dict[str, Any]:
    """Check everything, then copy the base into ``model.backbone.features``.

    Raises BaseRefError (and leaves the model untouched) on any mismatch.
    """
    import torch

    errs = validate_ref(ref, architecture)
    if errs:
        raise BaseRefError("; ".join(errs))
    folder = cache_root(premium_root) / ref["id"] / ref["version"]
    if not folder.is_dir():
        raise BaseRefError(f"{ref['id']} {ref['version']} is not in the local cache")
    if sha256_file(folder / MANIFEST) != ref["manifest_sha256"]:
        raise BaseRefError("base manifest does not match the approved plan")
    man = read_checked(folder)
    if man["id"] != ref["id"] or man["version"] != ref["version"]:
        raise BaseRefError("base manifest names a different base")
    if man["weights_sha256"] != ref["weights_sha256"]:
        raise BaseRefError("base weights hash does not match the approved plan")
    if man["architecture"] != architecture:
        raise BaseRefError(f"base is for {man['architecture']}, not {architecture}")
    arrays = tf.load(folder / WEIGHTS, MAX_WEIGHTS_BYTES)
    target = model.backbone.features.state_dict()
    if set(arrays) != set(target) or set(man["tensors"]) != set(target):
        raise BaseRefError("base tensor names do not match this model")
    state = {}
    for name, ref_t in target.items():
        a = arrays[name]
        if (
            list(a.shape) != list(ref_t.shape)
            or [str(a.dtype), list(a.shape)] != man["tensors"][name]
        ):
            raise BaseRefError(f"base tensor {name} has the wrong shape or type")
        if a.dtype.kind == "f" and not np.isfinite(a).all():
            raise BaseRefError(f"base tensor {name} has invalid values")
        t = torch.from_numpy(a)
        state[name] = (
            t.to(ref_t.dtype) if t.dtype != ref_t.dtype and t.is_floating_point() else t
        )
        if state[name].dtype != ref_t.dtype:
            raise BaseRefError(f"base tensor {name} has the wrong type")
    model.backbone.features.load_state_dict(state, strict=True)
    return {
        "id": man["id"],
        "version": man["version"],
        "family": man["family"],
        "tensors": len(state),
        "sources": [s.get("game") for s in man["sources"]],
    }
