"""Offline bundle export, safe loading, network-denied parity and ModelHub
candidate registration.

Bundle layout::

    <bundle>/model.pth             # legacy save_model() checkpoint: tensors + primitives
    <bundle>/student_manifest.json # provenance, preprocessing, label schema, metrics, hashes
    <bundle>/model_card.md

``model.pth`` contains only tensors and plain Python values, so it loads with
``torch.load(weights_only=True)`` (no arbitrary code execution) and is also
readable by the existing ModelHub/inference loaders. The bundle has no teacher
keys, endpoints or cloud dependency. The Crafter player uses plain JSON in
that same store slot, explicitly identified by its architecture and format.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
import socket
import time
from pathlib import Path
from typing import Any, Iterator, Optional

import numpy as np

BUNDLE_VERSION = 1


class ExportError(RuntimeError):
    pass


class NetworkDenied(OSError):
    pass


@contextlib.contextmanager
def deny_network() -> Iterator[None]:
    """Make any outbound socket connection in this process fail."""
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_cc = socket.create_connection

    def _deny(*_a, **_k):
        raise NetworkDenied("network access denied during offline validation")

    socket.socket.connect = _deny  # type: ignore[assignment]
    socket.socket.connect_ex = _deny  # type: ignore[assignment]
    socket.create_connection = _deny  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = orig_connect  # type: ignore[assignment]
        socket.socket.connect_ex = orig_connect_ex  # type: ignore[assignment]
        socket.create_connection = orig_cc  # type: ignore[assignment]


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_bundle(model, out_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    from bot_mmorpg.scripts.models_pytorch import save_model

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    arch = manifest["architecture"]
    weights = out_dir / "model.pth"
    save_model(
        model,
        str(weights),
        model_name=arch,
        autoteach_bundle_version=BUNDLE_VERSION,
        input_shape=list(manifest["preprocessing"]["input_shape"]),
    )
    man = dict(manifest)
    man["bundle_version"] = BUNDLE_VERSION
    man["weights_file"] = "model.pth"
    man["weights_sha256"] = _sha256(weights)
    man["exported_at"] = time.time()
    (out_dir / "student_manifest.json").write_text(
        json.dumps(man, indent=2, sort_keys=True), encoding="utf-8"
    )
    (out_dir / "model_card.md").write_text(model_card(man), encoding="utf-8")
    return man


def load_bundle(bundle_dir: Path, *, expected_architecture: Optional[str] = None):
    """Rebuild the student from a bundle without executing pickled code."""
    bundle_dir = Path(bundle_dir)
    man = json.loads((bundle_dir / "student_manifest.json").read_text(encoding="utf-8"))
    if (
        expected_architecture is not None
        and man["architecture"] != expected_architecture
    ):
        raise ExportError("unexpected player architecture")
    weights = bundle_dir / "model.pth"
    if man["weights_file"] != weights.name or _sha256(weights) != man["weights_sha256"]:
        raise ExportError("weights hash mismatch")
    if man["architecture"] == "crafter_policy":
        from ..gameplay.crafter_policy import Policy

        if (
            man.get("game_id") != "crafter"
            or man.get("weights_format") != "json"
            or man.get("bundle_version") != BUNDLE_VERSION
        ):
            raise ExportError("invalid Crafter manifest")
        # This player has 63 coefficients. Do not expand a full-sized Torch
        # download into a potentially huge JSON object before validation.
        if weights.stat().st_size > 64 * 1024:
            raise ExportError("oversized Crafter weights")
        return Policy(json.loads(weights.read_text(encoding="utf-8"))), man

    import torch

    from bot_mmorpg.scripts.models_pytorch import get_model

    from . import aim_net

    ckpt = torch.load(weights, map_location="cpu", weights_only=True)
    if (
        man["architecture"] == "kart_pilot"
    ):  # the SuperTuxKart driver: two inputs (3D frames + minimap)
        from bot_mmorpg.plugins.gameplay.kart_pilot import build_model

        model = build_model(pretrained=False)
        model.load_state_dict(ckpt["model_state_dict"])
        model.eval()
        return model, man
    if (
        man["architecture"] == "luanti_wood_eyes"
    ):  # the Luanti wood player's eyes: a map of what is where
        from bot_mmorpg.plugins.gameplay.luanti_eyes import build_model

        model = build_model()
        model.load_state_dict(ckpt["model_state_dict"])
        model.eval()
        return model, man
    if (
        man["architecture"] == "luanti_maze_explorer"
    ):  # the explorer: eyes that know places again, legs that walk corridors
        from bot_mmorpg.plugins.explorer.model import build_model

        model = build_model()
        model.load_state_dict(ckpt["model_state_dict"])
        model.eval()
        return model, man
    if (
        man["architecture"] == "gfootball_mlp"
    ):  # the neural football player: the game's numbers in, 19 actions out
        from bot_mmorpg.plugins.gameplay.football_net import build_model

        model = build_model()
        model.load_state_dict(ckpt["model_state_dict"])
        model.eval()
        return model, man
    if man["architecture"] == aim_net.ARCHITECTURE:  # "all my keys + mouse": also says where to point  # fmt: skip
        model = aim_net.build_model(len(man["label_schema"]["classes"]))
    else:
        model = get_model(
            man["architecture"],
            num_actions=len(man["label_schema"]["classes"]),
            pretrained=False,
        )
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()
    return model, man


def parity_check(
    model, bundle_dir: Path, frames: np.ndarray, atol: float = 1e-4
) -> dict[str, Any]:
    """Reload the bundle with the network denied and compare outputs."""
    import torch

    model.eval()
    x = (
        torch.from_numpy(np.ascontiguousarray(frames))
        .permute(0, 3, 1, 2)
        .float()
        .div_(255.0)
    )
    with torch.no_grad():
        ref = model(x)
    with deny_network():
        loaded, _ = load_bundle(bundle_dir)
        with torch.no_grad():
            out = loaded(x)
    diff = float((ref - out).abs().max().item())
    same_argmax = bool(torch.equal(ref.argmax(1), out.argmax(1)))
    return {
        "max_abs_diff": diff,
        "argmax_equal": same_argmax,
        "ok": diff <= atol and same_argmax,
        "samples": len(frames),
    }


def model_card(man: dict[str, Any]) -> str:
    m = man.get("metrics", {})
    lines = [
        f"# {man.get('model_id', 'AutoTeach student')}",
        "",
        "Status: **candidate for human review** -- not activated.",
        "",
        f"- Game/task: {man.get('game_id')} / {man.get('task_id')} (platform {man.get('platform_id')})",
        f"- Learning mode: {man.get('mode')}; teacher: {man.get('teacher_route')}",
        f"- Architecture: {man.get('architecture')} (pretrained=False)",
        f"- Plan hash: {man.get('plan_hash')}",
        f"- Dataset: {man.get('dataset_id')} split {man.get('split_id')}",
        f"- Label provenance: {json.dumps(man.get('label_provenance', {}))}",
        "",
        "## Measured results (independent held-out evaluation)",
        "",
        "```json",
        json.dumps(m, indent=2, sort_keys=True),
        "```",
        "",
        "## Intended use and limitations",
        "",
        "- For your own use on your own PC, at your own responsibility (some online games forbid bots).",
        "- It knows only what it was shown: the stated game and task.",
        "- Simulator results do not transfer to console or PC games.",
        "- A good score on recorded pictures does not promise good play: try it and watch it.",
    ]
    return "\n".join(lines) + "\n"


def register_candidate(
    bundle_dir: Path, data_root: Path, game_id: str, model_id: str
) -> Path:
    """Copy the bundle into ModelHub's trained_models/<game>/<model_id>/ as a
    *testing* (candidate) entry. Never touches active_model.json."""
    from .dataset import contained, safe_id

    dest = contained(
        Path(data_root), "trained_models", safe_id(game_id), safe_id(model_id)
    )
    if dest.exists():
        raise ExportError(f"model {model_id} already registered")
    shutil.copytree(bundle_dir, dest)
    man = json.loads((dest / "student_manifest.json").read_text(encoding="utf-8"))
    meta = _modelhub_metadata(man, dest)
    (dest / "metadata.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )
    (dest / "profile.json").write_text(
        json.dumps(
            {
                "profile_name": model_id,
                "game": game_id,
                "type": "autoteach_candidate",
                "architecture": man["architecture"],
                "dataset_id": man.get("dataset_id"),
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "status": "candidate",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return dest


def _modelhub_metadata(man: dict[str, Any], dest: Path) -> dict[str, Any]:
    shape = man["preprocessing"]["input_shape"]
    classes = man["label_schema"]["classes"]
    try:  # reuse ModelHub's schema when the repo-root package is importable
        from modelhub.model_metadata import (
            InputSpec,
            ModelMetadata,
            OutputSpec,
            TrainingConfig,
        )

        md = ModelMetadata(
            model_id=man["model_id"],
            model_name=man["model_id"],
            game_id=man["game_id"],
            game_name=man["game_id"],
            description="Premium AutoTeach candidate (review only)",
            input_spec=InputSpec(
                width=shape[1], height=shape[0], channels=shape[2], color_space="RGB"
            ),
            output_spec=OutputSpec(
                num_classes=len(classes),
                class_names=list(classes),
                activation="sigmoid",
            ),
            training_config=TrainingConfig(
                architecture=man["architecture"],
                learning_rate=man.get("learning_rate", 0.0),
                optimizer="adamw",
                loss_function="bce_with_logits",
                batch_size=man.get("batch_size", 0),
                epochs_total=man.get("epochs_total", 0),
            ),
            checkpoint_files=["model.pth"],
            model_hash=man["weights_sha256"],
            tags=["autoteach", "candidate", man["game_id"]],
            status="testing",
            dataset_ids=[man.get("dataset_id", "")],
            parent_model_id=man.get("parent_model_id"),
            extra={
                "autoteach": {
                    "plan_hash": man.get("plan_hash"),
                    "metrics": man.get("metrics"),
                }
            },
        )
        return md.to_dict()
    except Exception:  # noqa: BLE001 -- shipped installs may lack modelhub on sys.path
        return {
            "model_id": man["model_id"],
            "game_id": man["game_id"],
            "status": "testing",
            "checkpoint_files": ["model.pth"],
            "model_hash": man["weights_sha256"],
            "extra": {
                "autoteach": {
                    "plan_hash": man.get("plan_hash"),
                    "metrics": man.get("metrics"),
                }
            },
        }


def bundle_size_mb(path: Path | None) -> float:
    if path is None or not Path(path).exists():
        return 0.0
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file()) / 1e6
