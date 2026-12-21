"""G01: the real model inventory, read from the live sources (development only).

For every model on the admin's approved list it records the pinned revision and
weights hash, whether the repo's current file still matches the approved hash, the
score written on the card, the evidence video (repo `evidence.mp4` and/or the videos
dataset), the latest fresh score in the local factory scoreboard, and what kind of
model it is. Nothing is inferred from documentation; anything missing is "unknown".

    .venv/bin/python devtools/sim_games/batch/inventory.py --out docs/model-inventory

Writes <out>.json (machine-readable) and <out>.md (table). Read-only: it never
changes the approved list or any repo.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "devtools" / "sim_games"))

from bot_mmorpg.plugins.ai_training import store  # noqa: E402

VIDEOS = "ruslanmv/bot-mmorpg-ai-videos"
# Everything published so far answers a question about a picture. A model only counts
# as a gameplay policy when a controller report exists (none yet).
KIND = "perception"


def _json(url: str):
    try:
        return json.loads(store._fetch(url, store.MAX_API_BYTES).decode("utf-8"))
    except Exception as e:  # noqa: BLE001 -- recorded as unknown
        return {"_error": str(e)[:120]}


def _card_field(text: str, key: str):
    if not text.startswith("---"):
        return None
    for line in text.split("---", 2)[1].splitlines():
        if line.strip().startswith(key + ":"):
            return line.split(":", 1)[1].strip().strip('"')
    return None


def inventory() -> dict:
    approved = store.approved_list()
    vids = _json(f"{store.HF_BASE}/api/datasets/{VIDEOS}")
    video_files = (
        {s.get("rfilename") for s in vids.get("siblings", [])}
        if "siblings" in vids
        else set()
    )
    scoreboard = {}
    try:
        import factory

        for row in factory.scores():
            scoreboard.setdefault(row.get("sim"), []).append(row)
    except Exception:  # noqa: BLE001
        pass
    rows = []
    for repo_id, e in sorted(approved.items()):
        name = repo_id.split("/", 1)[1]
        info = _json(f"{store.HF_BASE}/api/models/{repo_id}")
        files = (
            {s.get("rfilename") for s in info.get("siblings", [])}
            if "siblings" in info
            else set()
        )
        head = info.get("sha")
        try:
            card = store._fetch(
                f"{store.HF_BASE}/{repo_id}/resolve/main/README.md", 1 << 20
            ).decode("utf-8")
        except Exception:  # noqa: BLE001
            card = ""
        try:
            man = json.loads(
                store._fetch(
                    f"{store.HF_BASE}/{repo_id}/resolve/{head or 'main'}/student_manifest.json",
                    1 << 20,
                ).decode("utf-8")
            )
            current_weights = man.get("weights_sha256")
        except Exception:  # noqa: BLE001
            man, current_weights = {}, None
        rows.append(
            {
                "repo_id": repo_id,
                "audience": e.get("audience"),
                "approved_at": e.get("approved_at"),
                "approved_revision": e.get("revision"),
                "approved_weights_sha256": e.get("weights_sha256"),
                "head_revision": head,
                "head_weights_sha256": current_weights,
                "weights_match_approval": current_weights == e.get("weights_sha256")
                if current_weights
                else None,
                "kind": KIND,
                "game": _card_field(card, "game_name"),
                "license": _card_field(card, "license"),
                "card_score": _card_field(card, "score"),
                "classes": (man.get("label_schema") or {}).get("classes"),
                "evidence_in_repo": "evidence.mp4" in files,
                "evidence_in_dataset": f"{name}.mp4" in video_files,
                "controller_report": "controller-report.json" in files,
            }
        )
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "approved_models": len(rows),
        "public": sum(r["audience"] == "public" for r in rows),
        "dev": sum(r["audience"] == "dev" for r in rows),
        "with_evidence_video": sum(
            r["evidence_in_repo"] or r["evidence_in_dataset"] for r in rows
        ),
        "gameplay_policies": sum(r["controller_report"] for r in rows),
        "weights_mismatch": [
            r["repo_id"] for r in rows if r["weights_match_approval"] is False
        ],
        "models": rows,
        "local_fresh_scores": {k: v[-1] for k, v in scoreboard.items()},
    }


def markdown(inv: dict) -> str:
    lines = [
        "# Model inventory (generated)",
        "",
        f"Generated {inv['generated_at']} by `devtools/sim_games/batch/inventory.py` from the live "
        "approved list and Hugging Face. Do not edit by hand.",
        "",
        f"- Approved models: **{inv['approved_models']}** ({inv['public']} public, {inv['dev']} dev)",
        f"- With an evidence video: **{inv['with_evidence_video']}**",
        f"- Gameplay policies (with a controller report): **{inv['gameplay_policies']}**",
        f"- Weights no longer matching their approval: {inv['weights_mismatch'] or 'none'}",
        "",
        "| Model | Game | Audience | Kind | Card score | Weights = approved | Evidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in inv["models"]:
        ev = (
            "repo+dataset"
            if r["evidence_in_repo"] and r["evidence_in_dataset"]
            else (
                "repo"
                if r["evidence_in_repo"]
                else ("dataset" if r["evidence_in_dataset"] else "**missing**")
            )
        )
        match = {True: "yes", False: "**NO**", None: "unknown"}[
            r["weights_match_approval"]
        ]
        lines.append(
            f"| [{r['repo_id'].split('/')[1]}](https://huggingface.co/{r['repo_id']}) | {r['game'] or '?'} | "
            f"{r['audience']} | {r['kind']} | {r['card_score'] or '?'} | {match} | {ev} |"
        )
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", default="docs/model-inventory")
    a = p.parse_args(argv)
    inv = inventory()
    out = Path(a.out)
    out.with_suffix(".json").write_text(json.dumps(inv, indent=1) + "\n")
    out.with_suffix(".md").write_text(markdown(inv))
    print(
        json.dumps(
            {k: v for k, v in inv.items() if k not in ("models", "local_fresh_scores")},
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
