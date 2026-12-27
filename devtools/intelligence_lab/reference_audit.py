"""Audit of the approved model references toward "100 verified runnable references for 100 distinct games".

For every model on the approved list (or the given local bundle folders, downloaded at the pinned revision):

* smoke check offline (``reference_check.check_bundle``: weights digest, safe load, output shape; the two-input
  Kart Pilot gets its own controller check);
* the canonical game, from the website catalog (bundles trained by ``train_from_sim`` say ``game_id: custom``,
  so the manifest alone cannot name the game: that gap is reported);
* kind (watch / runnable) and, for runnable ones, the play package verdict;
* provenance fields present or ``unknown`` (plan hash, split, dataset, training job, code revision, environment,
  resources), never guessed.

Counts each distinct game once. Writes a private JSON report and prints a short summary.

    PYTHONPATH=src:. .venv/bin/python -m devtools.intelligence_lab.reference_audit --bundles DIR/autoteach-* \
        --approved DIR/approved.json --out report.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO = Path(__file__).resolve().parents[2]
PROVENANCE = (
    "plan_hash",
    "split_id",
    "dataset_id",
    "training_job",
    "code_revision",
    "environment",
    "resources",
)


def canonical_game(title: str) -> str:
    """'SuperTuxKart (the AI drives)' / 'FlightGear: banking…' -> 'supertuxkart' / 'flightgear'."""
    base = re.split(r"[:(]", title or "", maxsplit=1)[0].strip()
    base = re.sub(r"\s*\+.*$", "", base)  # 'ViZDoom + Freedoom' -> 'ViZDoom'
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "unknown"


def controller_check(path: Path) -> Dict[str, Any]:
    """Two-input Kart Pilot: hash-checked load, one forward pass on blank inputs, finite scores per steering bin."""
    import torch

    from bot_mmorpg.plugins.ai_training.export import deny_network
    from bot_mmorpg.plugins.gameplay import kart_pilot as kp

    with deny_network(), torch.inference_mode():
        model, man = kp.load(path)
        views = torch.zeros(1, kp.FRAMES, 3, kp.VIEW_H, kp.VIEW_W)
        maps = torch.zeros(1, 3, kp.MAP, kp.MAP)
        out = model(views, maps)
        if out.shape != (1, len(kp.STEER_BINS)) or not torch.isfinite(out).all():
            raise ValueError("invalid controller output")
    return {"model_id": man.get("model_id"), "weights_sha256": man["weights_sha256"]}


def audit(
    bundles: List[Path], approved: List[Dict[str, Any]], catalog: Dict[str, Any]
) -> Dict[str, Any]:
    from devtools.intelligence_lab.reference_check import check_bundle

    by_repo = {g["repo"]: g for g in catalog.get("games", []) if g.get("repo")}
    meta = {a["repo"].split("/")[-1]: a for a in approved}
    rows = []
    for b in bundles:
        name = b.name
        a = meta.get(name, {})
        repo = a.get("repo", f"?/{name}")
        man = json.loads((b / "student_manifest.json").read_text(encoding="utf-8"))
        row: Dict[str, Any] = {"repo": repo, "audience": a.get("audience"), "kind": a.get("kind", "watch"),
                               "architecture": man.get("architecture"), "manifest_game_id": man.get("game_id")}  # fmt: skip
        try:
            res = (
                controller_check(b)
                if man.get("architecture") == "kart_pilot"
                else check_bundle(b)
            )
            row["smoke"] = "pass"
            row["weights_sha256"] = res["weights_sha256"]
        except Exception as e:  # noqa: BLE001 -- reported, never hidden
            row["smoke"], row["smoke_error"] = "fail", str(e)[:200]
        if (
            a.get("weights_sha256")
            and row.get("weights_sha256")
            and a["weights_sha256"] != row["weights_sha256"]
        ):
            row["smoke"], row["smoke_error"] = (
                "fail",
                "weights differ from the approved digest",
            )
        title = (by_repo.get(repo) or {}).get("title")
        row["game"] = (
            canonical_game(title)
            if title
            else (
                man.get("game_id")
                if man.get("game_id") not in (None, "", "custom")
                else "unknown"
            )
        )
        row["game_source"] = "catalog" if title else "manifest"
        pm = b / "play_manifest.json"
        if pm.is_file():
            p = json.loads(pm.read_text(encoding="utf-8"))
            row["play_verdict"] = (p.get("evidence") or {}).get("verdict")
            c = p.get("controller")
            row["controller"] = (
                c.get("kind") if isinstance(c, dict) else c
            )  # older packages store a plain string
        row["provenance"] = {
            k: (man.get(k) if man.get(k) not in (None, "") else "unknown")
            for k in PROVENANCE
        }
        rows.append(row)
    ok = [r for r in rows if r["smoke"] == "pass"]
    games = sorted({r["game"] for r in ok})
    runnable = sorted(
        {
            r["game"]
            for r in ok
            if r["kind"] == "runnable" and r.get("play_verdict") == "PASS"
        }
    )
    return {
        "schema": "reference-audit.v1",
        "target_games": 100,
        "packages": len(rows), "smoke_passed": len(ok), "smoke_failed": len(rows) - len(ok),
        "distinct_games": len(games), "games": games,
        "runnable_games": len(runnable), "runnable": runnable,
        "public_games": len({r["game"] for r in ok if r["audience"] == "public"}),
        "manifest_game_id_custom": sum(1 for r in rows if r["manifest_game_id"] == "custom"),
        "provenance_unknown": {k: sum(1 for r in rows if r["provenance"][k] == "unknown") for k in PROVENANCE},
        "rows": rows,
    }  # fmt: skip


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bundles", nargs="+", type=Path, required=True)
    ap.add_argument(
        "--approved",
        type=Path,
        required=True,
        help="JSON list: repo, revision, weights_sha256, audience, kind",
    )
    ap.add_argument(
        "--catalog", type=Path, default=REPO / "docs" / "games" / "catalog.json"
    )
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rep = audit(
        a.bundles, json.loads(a.approved.read_text()), json.loads(a.catalog.read_text())
    )
    a.out.write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != "rows"}, indent=1))
    return int(rep["smoke_failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
