"""Offline smoke checks for trusted, local AutoTeach classification bundles."""

import argparse
import json
from pathlib import Path

from devtools.intelligence_lab.report import ALIASES, TARGET


def check_bundle(path: Path) -> dict:
    import torch

    from bot_mmorpg.plugins.ai_training.export import deny_network, load_bundle

    with deny_network(), torch.inference_mode():
        manifest = path / "student_manifest.json"
        if manifest.is_symlink() or (path / "model.pth").is_symlink():
            raise ValueError("Expected local bundle files")
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        if meta["weights_file"] != "model.pth":
            raise ValueError("Unexpected weights path")
        if meta["architecture"] == "kart_pilot":
            raise ValueError("Requires a separate two-input controller check")
        h, w, channels = meta["preprocessing"]["input_shape"]
        if channels != 3 or not (0 < h <= 1080 and 0 < w <= 1920):
            raise ValueError("Expected HWC RGB up to 1920x1080")
        classes = meta["label_schema"]["classes"]
        if not isinstance(classes, list) or len(classes) < 2:
            raise ValueError("Expected classification labels")
        game = meta["game_id"]
        if not isinstance(game, str) or not game.strip():
            raise ValueError("Missing game identity")
        model, man = load_bundle(path)
        logits = model(torch.zeros(1, 3, h, w))
        if logits.shape != (1, len(classes)) or not torch.isfinite(logits).all():
            raise ValueError("Invalid classification output")
        return {
            "game_id": ALIASES.get(game, game),
            "task_id": man["task_id"],
            "model_id": man["model_id"],
            "weights_sha256": man["weights_sha256"],
            "base_model": man.get("base_model"),
            "parent_model_id": man.get("parent_model_id"),
            "plan_hash": man.get("plan_hash"),
            "split_id": man.get("split_id"),
        }


def audit(paths):
    passed, failures = [], []
    for path in paths:
        try:
            passed.append(check_bundle(path))
        except Exception as exc:
            failures.append({"bundle": path.name, "error": str(exc)})
    return {
        "schema": "local-smoke.v1",
        "target": TARGET,
        "distinct_game_ids_smoke_passed": len({r["game_id"] for r in passed}),
        "passed": passed,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", nargs="+", type=Path)
    report = audit(parser.parse_args().bundles)
    print(json.dumps(report, indent=2))
    return int(bool(report["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
