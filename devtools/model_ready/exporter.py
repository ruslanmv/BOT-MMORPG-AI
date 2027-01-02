"""G06: Model Ready Exporter -- a verified `model-ready.v1` manifest for AI Video Studio.

Development/admin tool. It never uploads, publishes or approves anything: it reads the
admin's approved list and the model's pinned Hugging Face revision, checks that the
weights there still match the approval, and writes one deterministic JSON file that
AI Video Studio can import. Field names follow AI Video Studio's
docs/GAME_MEDIA_FACTORY.md ("Proposed model-ready.v1 fields"). Status stays
"draft" until the Studio session confirms the schema.

    .venv/bin/python devtools/model_ready/exporter.py export ruslanmv/autoteach-supertuxkart-karts --out mr.json
    .venv/bin/python devtools/model_ready/exporter.py validate mr.json [--online]

Never fabricates: unknown values are null (e.g. game_digest, signature), a perception
model carries no control certification, and every export is re-checked against the
live approved list before it is written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from bot_mmorpg.plugins.ai_training import store  # noqa: E402

SCHEMA = "bot-model-export.v1"  # G06 draft name (Studio keeps "model-ready.v1" for its own manifest)
LEGACY_SCHEMAS = ("model-ready.v1",)  # earlier exports still validate
FRESH_TESTS = (
    Path(__file__).resolve().parents[2] / "docs" / "model-ready" / "fresh_tests.json"
)
VIDEOS = "ruslanmv/bot-mmorpg-ai-videos"
KINDS = ("perception", "policy", "hybrid")
MAX_VIDEO_BYTES = 80 * 1024 * 1024
_HEX = re.compile(r"^[0-9a-f]+$")
Fetch = Callable[[str, int], bytes]


class ExportError(ValueError):
    pass


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _card_field(text: str, key: str) -> Optional[str]:
    if not text.startswith("---"):
        return None
    for line in text.split("---", 2)[1].splitlines():
        if line.strip().startswith(key + ":"):
            return line.split(":", 1)[1].strip().strip('"')
    return None


def _catalog_game(repo_id: str) -> Dict[str, Any]:
    d = json.loads((REPO / "devtools" / "sim_games" / "catalog.json").read_text(encoding="utf-8"))
    games = next(v for v in d.values() if isinstance(v, list))
    hits = [g for g in games if g.get("model") == repo_id and g.get("official_site")]
    return hits[-1] if hits else {}


def _git_commit() -> Optional[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def _fresh_test(repo_id: str, card: str) -> Optional[Dict[str, Any]]:
    """The fresh test as BOT knows it, re-checked against the card's own numbers."""
    try:
        known = json.loads(FRESH_TESTS.read_text(encoding="utf-8")).get(repo_id)
    except (OSError, ValueError):
        known = None
    if not known:
        return None
    row = next((ln for ln in card.splitlines() if "honest test" in ln.lower()), "")
    m = re.search(r"(\d+)\s*/\s*(\d+)", row)
    if not m or (int(m.group(1)), int(m.group(2))) != (
        known["numerator"],
        known["denominator"],
    ):
        raise ExportError(
            f"{repo_id}: fresh_tests.json numbers differ from the model card"
        )
    return {
        k: known[k]
        for k in (
            "metric_name",
            "numerator",
            "denominator",
            "baseline",
            "levels",
            "excluded",
        )
    }


def _presentation(name: str, fetch: Fetch) -> Optional[Dict[str, Any]]:
    """The published clean capture (presentation/<name>.*), if any: hashes from its provenance."""
    base = f"{store.HF_BASE}/datasets/{VIDEOS}/resolve/main/presentation/{name}"
    try:
        prov = json.loads(fetch(base + ".json", 1 << 20).decode("utf-8"))
    except Exception:  # noqa: BLE001 -- not published (yet)
        return None
    return {"path": f"presentation/{name}.mp4", "video_sha256": prov.get("video_sha256"),
            "events": f"presentation/{name}.events.jsonl", "events_sha256": prov.get("events_sha256"),
            "provenance_schema": prov.get("schema"), "frames": prov.get("frames"), "fps": prov.get("fps")}  # fmt: skip


def build(repo_id: str, fetch: Fetch = store._fetch, approved: Optional[dict] = None,
          bot_commit: Optional[str] = None, game: Optional[dict] = None) -> Dict[str, Any]:  # fmt: skip
    approved = store.approved_list(fetch) if approved is None else approved
    entry = approved.get(repo_id)
    if entry is None:
        raise ExportError(f"{repo_id} is not on the approved list")
    rev, weights = entry["revision"], entry["weights_sha256"]
    man_bytes = fetch(
        f"{store.HF_BASE}/{repo_id}/resolve/{rev}/student_manifest.json", 1 << 20
    )
    man = json.loads(man_bytes.decode("utf-8"))
    if man.get("weights_sha256") != weights:
        raise ExportError(
            "pinned revision's weights do not match the approved fingerprint"
        )
    card = fetch(f"{store.HF_BASE}/{repo_id}/resolve/{rev}/README.md", 1 << 20).decode(
        "utf-8", "replace"
    )
    name = repo_id.split("/", 1)[1]
    try:
        video = fetch(
            f"{store.HF_BASE}/datasets/{VIDEOS}/resolve/main/{name}.mp4",
            MAX_VIDEO_BYTES,
        )
        evidence = {"url": f"{store.HF_BASE}/datasets/{VIDEOS}/resolve/main/{name}.mp4", "sha256": _sha(video),
                    "kind": "prediction_clip_on_unseen_data"}  # fmt: skip
    except Exception:  # noqa: BLE001
        evidence = None
    game = _catalog_game(repo_id) if game is None else game
    fresh = _fresh_test(repo_id, card)
    try:
        _known = json.loads(FRESH_TESTS.read_text(encoding="utf-8")).get(repo_id)
    except (OSError, ValueError):
        _known = None
    controller_report = None  # no published model has one yet; perception only
    kind = "perception" if controller_report is None else "policy"
    event_key = f"{repo_id}|{rev}|{weights}"
    doc = {
        "schema": SCHEMA,
        "status": "draft",
        "event_id": _sha(event_key.encode())[:32],
        "occurred_at": entry.get("approved_at"),
        "game": {
            "game_id": game.get("id") or man.get("game_id"),
            "title": _card_field(card, "game_name") or game.get("name"),
            "version": game.get("name"),
            "official_url": game.get("official_site"),
            "license": game.get("license"),
            "offline_interface": game.get("install"),
            "game_digest": None,  # not recorded yet
        },
        "source": {
            "bot_repo": "ruslanmv/BOT-MMORPG-AI",
            "bot_commit": bot_commit if bot_commit is not None else _git_commit(),
            "factory_job_id": man.get("model_id"),
            "plan_hash": man.get("plan_hash"),
            "dataset_id": man.get("dataset_id"),
            "split_id": man.get("split_id"),
        },
        "model": {
            "model_repo": repo_id,
            "hf_commit": rev,
            "weights_sha256": weights,
            "manifest_sha256": _sha(man_bytes),
            "model_kind": kind,
            "task": man.get("task_id"),
            "architecture": man.get("architecture"),
            "preprocessing": man.get("preprocessing"),
            "label_schema": man.get("label_schema"),
            "model_license": _card_field(card, "license"),
            "limitations": "Answers a question about one picture; it does not play the game."
            if kind == "perception"
            else None,  # fmt: skip
        },
        "limitations": (_known.get("limitations") if _known else None),
        "evaluation": {
            "card_score": _card_field(card, "score"),
            "metrics": man.get("metrics"),
            "baseline": "always the most common answer (macro-F1); gate needs +0.10 on fresh data",
            "evaluation_report_sha256": None,
        },
        "metrics": {"fresh_test": fresh},
        "driver": (_known.get("driver") if _known else None),
        "presentation": _presentation(name, fetch),
        "evidence": evidence,
        "control_certification": controller_report,
        "rights": {
            "game_license": game.get("license"),
            "model_license": _card_field(card, "license"),
            "credits": f"{_card_field(card, 'game_name') or game.get('name')} by its developers "
            f"({game.get('official_site')}); model by BOT-MMORPG-AI",
            "footage": "free open-source game, recorded locally offline; game assets keep their licence",
        },
        "approvals": {
            "model_approved": True,
            "audience": entry.get("audience"),
            "registry": store.APPROVED_URL,
            "gameplay_approved": False,
            "media_approved": False,
        },
        "signature": None,  # no trusted signer configured: never invented
    }
    errs = validate(doc)
    if errs:
        raise ExportError("; ".join(errs))
    return doc


def _walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def validate(doc: Any) -> List[str]:
    e: List[str] = []
    if not isinstance(doc, dict) or doc.get("schema") not in (SCHEMA, *LEGACY_SCHEMAS):
        return [f"schema must be {SCHEMA}"]
    for sec in ("game", "source", "model", "evaluation", "rights", "approvals"):
        if not isinstance(doc.get(sec), dict):
            e.append(f"missing section {sec}")
    if e:
        return e
    m, r, a = doc["model"], doc["rights"], doc["approvals"]
    for k, n in (("weights_sha256", 64), ("manifest_sha256", 64), ("hf_commit", 40)):
        v = str(m.get(k) or "")
        if len(v) != n or not _HEX.match(v):
            e.append(f"model.{k} must be {n} hex characters")
    if m.get("model_kind") not in KINDS:
        e.append(f"model.model_kind must be one of {KINDS}")
    cert = doc.get("control_certification")
    if m.get("model_kind") == "perception" and cert is not None:
        e.append("a perception model cannot carry a control certification")
    if m.get("model_kind") in ("policy", "hybrid") and not cert:
        e.append("a policy/hybrid model needs a control certification")
    if not r.get("game_license") or not r.get("model_license"):
        e.append("rights: game and model licences are required")
    if not doc["game"].get("official_url"):
        e.append("game.official_url is required (credit the official site)")
    if a.get("model_approved") is not True or a.get("audience") not in (
        "dev",
        "public",
    ):
        e.append("approvals: only approved dev/public models can be exported")
    pres = doc.get("presentation")
    if pres is not None and not all(
        isinstance(pres.get(k), str) and len(pres[k]) == 64
        for k in ("video_sha256", "events_sha256")
    ):
        e.append("presentation hashes must be SHA-256")
    ft = (doc.get("metrics") or {}).get("fresh_test")
    if ft is not None and not (0 < ft.get("numerator", -1) <= ft.get("denominator", 0)):
        e.append("metrics.fresh_test needs 0 < numerator <= denominator")
    ev = doc.get("evidence")
    if ev is not None and not (
        isinstance(ev.get("sha256"), str) and len(ev["sha256"]) == 64
    ):
        e.append("evidence.sha256 must be a SHA-256")
    for path, v in _walk(doc):
        if isinstance(v, str) and (
            "/../" in v or v.startswith("../") or v.endswith("/..")
        ):
            e.append(f"{path}: path traversal")
        if isinstance(v, str) and re.search(
            r"hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}", v
        ):
            e.append(f"{path}: looks like a credential")
    return e


def check_registry(doc: Dict[str, Any], approved: Dict[str, Any]) -> List[str]:
    """The manifest must still match the live approved list (revision and weights)."""
    m = doc["model"]
    entry = approved.get(m["model_repo"])
    if entry is None:
        return ["model is no longer approved"]
    out = []
    if entry["revision"] != m["hf_commit"]:
        out.append("approved revision changed since export")
    if entry["weights_sha256"] != m["weights_sha256"]:
        out.append("approved weights changed since export")
    return out


def dumps(doc: Dict[str, Any]) -> str:
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("repo_id")
    ex.add_argument("--out", required=True)
    va = sub.add_parser("validate")
    va.add_argument("file")
    va.add_argument(
        "--online", action="store_true", help="also re-check the live approved list"
    )
    a = p.parse_args(argv)
    if a.cmd == "export":
        doc = build(a.repo_id)
        Path(a.out).write_text(dumps(doc))
        print(
            json.dumps(
                {
                    "written": a.out,
                    "event_id": doc["event_id"],
                    "kind": doc["model"]["model_kind"],
                }
            )
        )
        return 0
    doc = json.loads(Path(a.file).read_text())
    errs = validate(doc) + (
        check_registry(doc, store.approved_list())
        if a.online and not validate(doc)
        else []
    )
    print(json.dumps({"valid": not errs, "errors": errs}, indent=1))
    return 0 if not errs else 1


if __name__ == "__main__":
    raise SystemExit(main())
