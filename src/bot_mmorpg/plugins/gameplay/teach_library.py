"""Teach it to play: what the player already has, their recordings and their own AIs, also after the app was closed.

Everything is read from the app's own folders (``premium/datasets/me-*``, ``premium/mmorpg_runs``, ``premium/jobs``)
and, when the player chose one in Settings, the Recordings drive (``ai_training.storage``).
A recording is the player's own play: they can delete it here at any time.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


def _json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def recordings(data_root: Path) -> List[Dict[str, Any]]:
    from .teach_play import selection

    from ..ai_training import storage

    out, seen = [], set()
    mans = [man for root in storage.read_roots(Path(data_root)) for man in sorted(root.glob("me-*/manifest.json"))]  # fmt: skip
    for man in mans:  # the normal folder first: an id found there wins
        m = _json(man)
        if m is None or not m.get("episodes") or man.parent.name in seen:
            continue
        seen.add(man.parent.name)
        pictures = sum(int(e.get("frames", 0)) for e in m["episodes"])
        space = (m.get("mmorpg_actions") or {}).get("space", "")
        out.append({
            "id": man.parent.name, "game": m.get("game") or _game_of(man.parent.name), "pictures": pictures,
            "minutes": round(pictures / 600, 1), "created": float(m.get("created_at", 0)), "space": space,
            "layout": m.get("layout") or ("mmorpg" if space else "wasd"),
            "window": (m.get("window") or {}).get("title", ""),
            "selection": None if space else selection(man.parent.name),  # W A S D: the normal AutoTeach plan
        })  # fmt: skip
    return sorted(out, key=lambda r: -r["created"])


def same_game(data_root: Path, dataset_id: str) -> List[str]:
    """The player's other recordings of the same game that were made the same way: an AI learns from all of them."""
    from ..ai_training import storage

    # one AI learns from recordings in one folder
    root = storage.root_of(Path(data_root), dataset_id)
    ours = _json(root / dataset_id / "manifest.json") or {}
    name = str(ours.get("game") or _game_of(dataset_id)).strip().lower()
    schema = ours.get("mmorpg_actions") or {}
    out = []
    for r in recordings(data_root):
        if r["id"] == dataset_id or str(r["game"]).strip().lower() != name:
            continue
        if not (root / r["id"]).is_dir():
            continue
        other = _json(root / r["id"] / "manifest.json") or {}
        theirs = other.get("mmorpg_actions") or {}
        if (
            schema.get("space") == "keys"
            and theirs.get("space") == "keys"
            and theirs.get("actions") == schema.get("actions")
        ):
            out.append(r["id"])
    return out[:20]


def _game_of(dataset_id: str) -> str:
    """me-my-game-20261224-191236 -> my game (recordings from before the name was saved)."""
    parts = dataset_id.split("-")[1:]
    return " ".join(parts[:-2] if len(parts) > 2 else parts)


def ais(data_root: Path) -> List[Dict[str, Any]]:
    """The player's own AIs that passed their check; ``ref`` is what ▶ Play takes."""
    premium = Path(data_root) / "premium"
    out = []
    for man in sorted((premium / "mmorpg_runs").glob("*/student_manifest.json")):
        m = _json(man)
        if m is None or not str(m.get("dataset_id", "")).startswith("me-"):
            continue
        test = (m.get("metrics") or {}).get("actions") or {}
        base = (m.get("baseline_metrics") or {}).get("actions") or {}
        play = m.get("play") or {}
        out.append({
            "ref": "mmo:" + man.parent.name, "game": m.get("game") or _game_of(m["dataset_id"]),
            "created": float(m.get("exported_at", 0)), "score": test.get("micro_f1"), "baseline": base.get("micro_f1"),
            "keys": [k for k, r in (play.get("policy") or {}).items() if r],
            "window": (m.get("window") or {}).get("title", ""), "layout": "mmorpg", "dataset_id": m["dataset_id"],
            "check": (m.get("metrics") or {}).get("keys"), "aim": (m.get("metrics") or {}).get("aim"),
            "too_rare": play.get("too_rare"),
        })  # fmt: skip
    for path in sorted((premium / "jobs").glob("*.json")):
        j = _json(path)
        ds_id = str(((j or {}).get("plan") or {}).get("dataset_id") or "")
        if j is None or j.get("state") != "review_ready" or not ds_id.startswith("me-"):
            continue
        bundle = premium / "runs" / path.stem / "bundle" / "student_manifest.json"
        if bundle.is_file():
            test = ((j.get("metrics") or {}).get("test") or {})  # fmt: skip
            out.append({
                "ref": path.stem, "game": _game_of(ds_id), "created": bundle.stat().st_mtime,
                "score": (test.get("candidate") or {}).get("accuracy"),
                "baseline": (test.get("baseline_majority") or {}).get("accuracy"),
                "keys": ["W", "A", "S", "D", "Space"], "window": "", "layout": "wasd", "dataset_id": ds_id,
            })  # fmt: skip
    return sorted(out, key=lambda a: -a["created"])


def library(data_root: Path) -> Dict[str, Any]:
    return {"recordings": recordings(data_root), "ais": ais(data_root)}


def delete(data_root: Path, kind: str, ref: str) -> Dict[str, Any]:
    """Delete one recording or one AI the player made here. Models in ModelHub are managed there."""
    from ..ai_training import storage
    from ..ai_training.dataset import contained, safe_id

    premium = Path(data_root) / "premium"
    if kind == "recording" and ref.startswith("me-"):
        folder, proof = contained(storage.root_of(Path(data_root), safe_id(ref)), safe_id(ref)), "manifest.json"  # fmt: skip
    elif kind == "ai" and ref.startswith("mmo:"):
        folder, proof = contained(premium / "mmorpg_runs", safe_id(ref[4:])), "student_manifest.json"  # fmt: skip
    else:
        raise ValueError("only your own recordings and AIs can be deleted here")
    if not (folder / proof).is_file():
        raise FileNotFoundError("not found: it may already be deleted")
    shutil.rmtree(folder)
    return library(data_root)
