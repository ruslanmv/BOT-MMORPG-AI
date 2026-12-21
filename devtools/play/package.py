"""Generic play package builder (play-package.v1) for any runnable game (dev only).

A game's own play script (e.g. devtools/play/carracing_play.py) runs the frozen player on its final-test seeds and
writes play-events.v1 logs plus a summary; this module turns that into a package folder the Model Store and the
AI Video Studio can use, and checks that nothing required is missing:

    from package import build_package
    build_package(out, bundle=..., game_id=..., game=..., controller_kind="hybrid", controller_note=...,
                  metric=..., pass_rule=..., verdict=..., results={"student": {...}, "random": {...}},
                  seeds=[...], logs_dir=..., observation={...}, action_space=[...], safety={...},
                  rerun="...", requirements={...})

``verdict`` is computed by the game's script from its own pre-declared rule; this module never decides PASS.
``validate_manifest`` is also used by tests and by ``admin.py approve --kind runnable`` expectations.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "play-package.v1"
CONTROLLER_KINDS = ("learned", "hybrid", "scripted")
REQUIRED_EVIDENCE = ("metric", "pass_rule", "verdict", "seeds", "results")


def validate_manifest(m: Dict[str, Any]) -> List[str]:
    """Problems with a play manifest (empty list = fine)."""
    bad = []
    if m.get("schema") != SCHEMA:
        bad.append("schema must be play-package.v1")
    if m.get("kind") != "runnable":
        bad.append('kind must be "runnable"')
    if not m.get("game_id"):
        bad.append("game_id missing")
    c = m.get("controller")
    if not isinstance(c, dict) or c.get("kind") not in CONTROLLER_KINDS:
        bad.append(f"controller.kind must be one of {CONTROLLER_KINDS}")
    ev = m.get("evidence")
    if not isinstance(ev, dict):
        bad.append("evidence missing")
    else:
        bad += [
            f"evidence.{k} missing"
            for k in REQUIRED_EVIDENCE
            if ev.get(k) in (None, "", [], {})
        ]
        if ev.get("verdict") not in ("PASS", "FAIL"):
            bad.append("evidence.verdict must be PASS or FAIL")
        res = ev.get("results")
        if isinstance(res, dict) and len(res) < 2:
            bad.append("evidence.results needs the player and at least one baseline")
    if not m.get("rerun"):
        bad.append("rerun command missing")
    return bad


def build_package(
    out: Path,
    *,
    bundle: Optional[Path],
    game_id: str,
    game: str,
    controller_kind: str,
    controller_note: str,
    metric: str,
    pass_rule: str,
    verdict: str,
    results: Dict[str, Dict[str, float]],
    seeds: List[Any],
    logs_dir: Optional[Path],
    observation: Dict[str, Any],
    action_space: List[Dict[str, Any]],
    safety: Dict[str, Any],
    rerun: str,
    requirements: Dict[str, Any],
    extra_evidence: Optional[Dict[str, Any]] = None,
    doc: str = "",
) -> Dict[str, Any]:
    out = Path(out)
    (out / "play-events").mkdir(parents=True, exist_ok=True)
    if (
        bundle is not None
    ):  # learned/hybrid players ship their weights; scripted bots ship code instead
        for f in ("model.pth", "student_manifest.json"):
            shutil.copyfile(Path(bundle) / f, out / f)
    if logs_dir is not None:
        for f in sorted(Path(logs_dir).glob("play-events-*.jsonl")):
            shutil.copyfile(f, out / "play-events" / f.name)
    means = {k: round(sum(v.values()) / max(1, len(v)), 4) for k, v in results.items()}
    manifest: Dict[str, Any] = {
        "schema": SCHEMA,
        "kind": "runnable",
        "game_id": game_id,
        "game": game,
        "observation": observation,
        "action_space": action_space,
        "controller": {"kind": controller_kind, "note": controller_note},
        "safety": safety,
        "evidence": {
            "metric": metric,
            "pass_rule": pass_rule,
            "seeds": seeds,
            "results": results,
            "means": means,
            "verdict": verdict,
            "doc": doc,
            "play_logs": "play-events/play-events-<seed>.jsonl (play-events.v1)",
            **(extra_evidence or {}),
        },  # fmt: skip
        "rerun": rerun,
        "requirements": requirements,
    }
    problems = validate_manifest(manifest)
    if problems:
        raise ValueError("play manifest incomplete: " + "; ".join(problems))
    (out / "play_manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest
