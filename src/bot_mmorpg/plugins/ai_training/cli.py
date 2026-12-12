"""Command line for Premium AutoTeach evidence runs (offline, CPU, no network).

Examples::

    python -m bot_mmorpg.plugins.ai_training.cli catalog
    python -m bot_mmorpg.plugins.ai_training.cli demo --mode visual --data-root ./autoteach-demo
    python -m bot_mmorpg.plugins.ai_training.cli demo --mode simulator --effort quick --data-root ./autoteach-demo

``demo`` runs the same propose -> approve(hash) -> run pipeline the UI uses,
with the network denied for the whole run, and prints the job record.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .advisor import propose_plan
from .export import deny_network

SELECTIONS = {
    "simulator": {
        "game_id": "autoteach_courier",
        "platform_id": "research_sim",
        "connector_id": "research_simulator",
        "mode": "simulator_teacher",
        "task_id": "courier_navigation",
        "teacher_route": "planner",
    },
    "visual": {
        "game_id": "autoteach_courier",
        "platform_id": "research_sim",
        "connector_id": "research_simulator",
        "mode": "visual_only",
        "task_id": "scene_recognition",
        "teacher_route": "none",
    },
}


def predict(bundle_dir, images) -> list:
    """Label screenshots with an exported model (offline; weights load safely)."""
    import numpy as np
    from PIL import Image

    from . import evaluation as ev
    from . import export as ex

    model, man = ex.load_bundle(Path(bundle_dir))
    h, w = man["preprocessing"]["input_shape"][:2]
    classes = man["label_schema"]["classes"]
    frames = np.stack(
        [
            np.asarray(Image.open(p).convert("RGB").resize((w, h)), np.uint8)
            for p in images
        ]
    )
    picks = ev.predict_classes(model, frames)
    return [{"image": str(p), "label": classes[int(k)]} for p, k in zip(images, picks)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="autoteach")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalog")
    d = sub.add_parser("demo")
    d.add_argument("--mode", choices=sorted(SELECTIONS), default="simulator")
    d.add_argument(
        "--effort", choices=["quick", "balanced", "advanced"], default="quick"
    )
    d.add_argument("--data-root", required=True)
    d.add_argument("--seed", type=int, default=1234)
    d.add_argument(
        "--teacher-episodes", type=int, default=0, help="override (bounded by ceilings)"
    )
    d.add_argument("--rounds", type=int, default=-1, help="override improvement rounds")
    d.add_argument("--json-out", default="")
    pr = sub.add_parser("predict", help="try an exported model on your own pictures")
    pr.add_argument(
        "--bundle", required=True, help="model folder with student_manifest.json"
    )
    pr.add_argument("images", nargs="+", help="PNG or JPG screenshots")
    args = ap.parse_args(argv)

    if args.cmd == "predict":
        print(json.dumps(predict(args.bundle, args.images), indent=2))
        return 0

    if args.cmd == "catalog":
        from ..platform_bridge.platform_profiles import public_catalog

        print(json.dumps(public_catalog(), indent=2))
        return 0

    from .runner import AutoTeachManager

    sel = dict(SELECTIONS[args.mode], effort=args.effort, seed=args.seed)
    plan = propose_plan(sel)
    if args.teacher_episodes and plan.mode == "simulator_teacher":
        plan.teacher_episodes = args.teacher_episodes
    if args.rounds >= 0:
        plan.max_improvement_rounds = args.rounds
    plan.validate()
    approved = plan.plan_hash  # the CLI user approves by running the command
    print(
        f"[autoteach] plan {plan.plan_id} hash {approved[:16]}... effort={plan.effort}",
        flush=True,
    )
    mgr = AutoTeachManager(Path(args.data_root))
    with deny_network():
        rec = mgr.start(plan.to_dict(), approved, run_async=False)
    out = rec.to_dict()
    out["plan"] = {
        k: out["plan"][k]
        for k in (
            "plan_id",
            "effort",
            "mode",
            "task_id",
            "epochs",
            "teacher_episodes",
            "max_improvement_rounds",
            "eval_episodes",
            "seed",
        )
    }
    text = json.dumps(out, indent=2, sort_keys=True, default=str)
    if args.json_out:
        Path(args.json_out).write_text(text, encoding="utf-8")
    print(
        json.dumps(
            {
                "state": rec.state,
                "reason": rec.reason,
                "test": rec.metrics.get("test"),
                "gate": rec.metrics.get("gate"),
            },
            indent=2,
            default=str,
        )
    )
    return 0 if rec.state in ("review_ready", "rejected") else 1


if __name__ == "__main__":
    sys.exit(main())
