"""Model Store: find ready-made AutoTeach models on Hugging Face and add them to ModelHub.

Only public repositories tagged ``bot-mmorpg-ai`` are listed. A download fetches
``model.pth`` and ``student_manifest.json`` from one exact revision, checks the
weights' SHA-256 and loads them with ``torch.load(weights_only=True)`` before
anything is kept, then registers the model in ModelHub as a *testing* candidate
(never activated). The only host contacted is huggingface.co.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import export as ex

HF_BASE = "https://huggingface.co"
TAG = "bot-mmorpg-ai"
REQUIRED = ("model.pth", "student_manifest.json")
MAX_BYTES = {"model.pth": 200 * 1024 * 1024, "student_manifest.json": 1024 * 1024}
MAX_API_BYTES = 4 * 1024 * 1024
TIMEOUT_S = 30.0
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")

Fetch = Callable[[str, int], bytes]


class StoreError(Exception):
    """Shown to the player as is."""


def _fetch(url: str, max_bytes: int) -> bytes:
    if not url.startswith(HF_BASE + "/"):
        raise StoreError("the Model Store only talks to huggingface.co")
    req = urllib.request.Request(
        url, headers={"User-Agent": "BOT-MMORPG-AI-ModelStore/1"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 -- fixed https host
            data = r.read(max_bytes + 1)
    except OSError as e:
        raise StoreError(
            f"could not reach Hugging Face ({e}); check your internet"
        ) from e
    if len(data) > max_bytes:
        raise StoreError("download is larger than allowed")
    return data


def _json(fetch: Fetch, url: str) -> Any:
    try:
        return json.loads(fetch(url, MAX_API_BYTES).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise StoreError("Hugging Face sent an answer we could not read") from e


def _card(m: Dict[str, Any]) -> Dict[str, Any]:
    card = m.get("cardData") or {}
    files = {s.get("rfilename") for s in m.get("siblings") or []}
    name = m["id"].split("/", 1)[1]
    return {
        "repo_id": m["id"],
        "title": str(card.get("title") or name.replace("-", " ").title())[:80],
        "game": str(card.get("game_name") or "")[:60],
        "summary": str(card.get("summary") or "")[:200],
        "score": str(card.get("score") or "")[:60],
        "license": str(card.get("license") or "")[:40],
        "downloads": int(m.get("downloads") or 0),
        "likes": int(m.get("likes") or 0),
        "updated": str(m.get("lastModified") or "")[:10],
        "page": f"{HF_BASE}/{m['id']}",
        "ready": all(f in files for f in REQUIRED),
    }


def search(query: str = "", fetch: Fetch = _fetch) -> List[Dict[str, Any]]:
    """Public models tagged bot-mmorpg-ai, best first (most downloaded)."""
    params = {"filter": TAG, "full": "true", "cardData": "true", "limit": "50"}
    q = (query or "").strip()[:60]
    if q:
        params["search"] = q
    data = _json(fetch, f"{HF_BASE}/api/models?{urllib.parse.urlencode(params)}")
    if not isinstance(data, list):
        raise StoreError("Hugging Face sent an unexpected answer")
    out = []
    for m in data:
        if (
            not isinstance(m, dict)
            or m.get("private")
            or TAG not in (m.get("tags") or [])
        ):
            continue
        if not isinstance(m.get("id"), str) or not _REPO.match(m["id"]):
            continue
        c = _card(m)
        if c["ready"]:
            out.append(c)
    return sorted(out, key=lambda c: (-c["downloads"], -c["likes"], c["repo_id"]))


def _store_dir(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "store"


def download(
    repo_id: str,
    data_root: Path,
    register_root: Optional[Path] = None,
    fetch: Fetch = _fetch,
) -> Dict[str, Any]:
    """Fetch, verify and register one model. Returns what was added to ModelHub."""
    if not isinstance(repo_id, str) or not _REPO.match(repo_id):
        raise StoreError(
            "that does not look like a Hugging Face model name (owner/name)"
        )
    info = _json(fetch, f"{HF_BASE}/api/models/{repo_id}")
    if not isinstance(info, dict) or info.get("private"):
        raise StoreError("model not found")
    if TAG not in (info.get("tags") or []):
        raise StoreError(f"only models tagged '{TAG}' can be added from the store")
    sha = str(info.get("sha") or "")
    if not _SHA.match(sha):
        raise StoreError("Hugging Face did not say which version to download")
    files = {s.get("rfilename") for s in info.get("siblings") or []}
    missing = [f for f in REQUIRED if f not in files]
    if missing:
        raise StoreError(f"this model is missing {', '.join(missing)}")

    register_root = Path(register_root or data_root)
    store = _store_dir(data_root)
    store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        bundle = Path(tmp) / "bundle"
        bundle.mkdir()
        for name in REQUIRED:
            url = f"{HF_BASE}/{repo_id}/resolve/{sha}/{urllib.parse.quote(name)}"
            (bundle / name).write_bytes(fetch(url, MAX_BYTES[name]))
        try:
            _model, man = ex.load_bundle(bundle)  # hash check + weights_only load
        except Exception as e:  # noqa: BLE001 -- any failure means: do not keep it
            raise StoreError(f"the model failed its safety check ({e})") from e
        model_id, game_id = str(man["model_id"]), str(man["game_id"])
        (bundle / "store_source.json").write_text(
            json.dumps(
                {
                    "repo_id": repo_id,
                    "revision": sha,
                    "page": f"{HF_BASE}/{repo_id}",
                    "license": (info.get("cardData") or {}).get("license"),
                    "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        already = False
        try:
            dest = ex.register_candidate(bundle, register_root, game_id, model_id)
        except ex.ExportError:
            already = True
            dest = register_root / "trained_models" / game_id / model_id
        keep = store / repo_id.replace("/", "__")
        if keep.exists():
            shutil.rmtree(keep)
        shutil.copytree(bundle, keep)
    return {
        "repo_id": repo_id,
        "revision": sha,
        "model_id": model_id,
        "game_id": game_id,
        "classes": man["label_schema"]["classes"],
        "modelhub_dir": str(dest),
        "status": "testing",
        "already_installed": already,
    }


def installed(data_root: Path) -> List[Dict[str, Any]]:
    out = []
    store = _store_dir(data_root)
    if not store.is_dir():
        return out
    for d in sorted(store.iterdir()):
        src = d / "store_source.json"
        if src.is_file():
            try:
                out.append(json.loads(src.read_text(encoding="utf-8")))
            except ValueError:
                continue
    return out
