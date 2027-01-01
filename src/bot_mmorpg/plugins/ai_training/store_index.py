"""The online list behind "Download models": new games appear without a new app version.

One small file, ``store/v1/store.json`` in the admin's Hugging Face dataset, holds every AI the app offers
(docs/online-store-design.md). The app downloads it at most once an hour, keeps the last good copy for offline
use and searches it on this PC. Covers are separate files named by their own SHA-256; the sidecar fetches and
checks them, because the app's window may not load anything from the internet.

The list only decides what is SHOWN, which cover belongs to it and whether an AI was taken back. What may be
downloaded and played is still decided by the approved list and the checks in ``store.py`` and ``packages.py``.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import signing
from .store import HF_BASE, Fetch, StoreError, _fetch, compatible_name, installed

BASE = f"{HF_BASE}/datasets/ruslanmv/bot-mmorpg-ai-approved/resolve/main/store/v1"
SCHEMA = "bot-mmorpg-store.v1"
# What this app version can do with an AI. A newer kind of AI lists something that is not here,
# and is then shown with "Update the app first" instead of failing.
ABILITIES = frozenset({"watch.v1", "play.v1", "bot.v1"})
STATES = ("live", "retired", "blocked")
MAX_LIST, MAX_COVER, MAX_GAMES = 4 * 1024 * 1024, 120 * 1024, 5000
FRESH_S = 3600
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REV = re.compile(r"^[0-9a-f]{40}$")
_TEXT = {"id": 80, "title": 120, "game": 60, "genre": 20, "line": 240, "score": 200, "license": 40, "added": 10}  # fmt: skip


def body(data: Dict[str, Any]) -> bytes:
    """The bytes that are signed: everything except the signature itself."""
    keep = {k: v for k, v in data.items() if k not in ("signature", "key_id")}
    return json.dumps(
        keep, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def _folder(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "store-index"


def _write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, path)


def _https(url: Any) -> str:
    return url[:300] if isinstance(url, str) and url.startswith("https://") else ""


def _row(g: Any) -> Optional[Dict[str, Any]]:
    """One AI of the list with only the fields the app knows, or None if it is not usable."""
    if not isinstance(g, dict) or not compatible_name(str(g.get("repo") or "")):
        return None
    if g.get("place", "app") != "app" or g.get("state") not in STATES:
        return None
    if not _REV.match(str(g.get("revision") or "")):
        return None
    out: Dict[str, Any] = {k: str(g.get(k) or "")[:n] for k, n in _TEXT.items()}
    out.update(
        repo_id=g["repo"],
        revision=g["revision"],
        state=g["state"],
        kind="runnable" if g.get("kind") == "runnable" else "watch",
        package="bot" if g.get("package") == "bot" else "model",
        audience="dev" if g.get("audience") == "dev" else "public",
        tags=[str(t)[:30] for t in g.get("tags") or [] if isinstance(t, str)][:8],
        featured=g["featured"] if type(g.get("featured")) is int else 0,
        cover=g["cover"] if _SHA256.match(str(g.get("cover") or "")) else "",
        site=_https(g.get("site")),
        video=_https(g.get("video")),
        page=f"{HF_BASE}/{g['repo']}",
        approved=True,
        needs_update=not set(map(str, g.get("needs") or [])) <= ABILITIES,
    )
    return out


def _newer(mine: Dict[str, Any], row: Dict[str, Any], listed: Any) -> bool:
    """A player is pinned to its approved version. A watching AI keeps its newest card, so only other weights count."""
    if row["kind"] == "runnable":
        return mine.get("revision") != row["revision"]
    have = str(mine.get("weights_sha256") or "")
    return bool(
        _SHA256.match(have) and _SHA256.match(str(listed or "")) and have != listed
    )


def check(raw: bytes, newest: int = 0) -> Dict[str, Any]:
    """Refuse a list that is broken, not signed by the admin, or older than the one we already had."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise StoreError("the online game list could not be read") from e
    if (
        not isinstance(data, dict)
        or data.get("schema") != SCHEMA
        or type(data.get("number")) is not int
        or not isinstance(data.get("games"), list)
        or len(data["games"]) > MAX_GAMES
    ):
        raise StoreError("the online game list is not in a form this app understands")
    if (
        signing.TRUSTED_KEYS
    ):  # from the day the admin has a key, unsigned lists count for nothing
        pub, sig = (
            signing.TRUSTED_KEYS.get(str(data.get("key_id"))),
            data.get("signature"),
        )
        try:
            ok = bool(pub) and signing.verify(
                bytes.fromhex(pub), body(data), bytes.fromhex(sig)
            )
        except (TypeError, ValueError):
            ok = False
        if not ok:
            raise StoreError("the online game list is not signed by BOT-MMORPG-AI")
    if data["number"] < newest:
        raise StoreError("the online game list is older than the one on this PC")
    return data


def _saved(data_root: Path) -> Optional[Dict[str, Any]]:
    try:
        return check((_folder(data_root) / "store.json").read_bytes())
    except (OSError, StoreError):
        return None


def load(
    data_root: Path,
    fetch: Fetch = _fetch,
    refresh: bool = False,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """The games to show. Falls back to the copy on this PC; raises only if there is none."""
    file, now = _folder(data_root) / "store.json", time.time() if now is None else now
    data, problem = _saved(data_root), ""
    age = now - file.stat().st_mtime if data else None
    if data is None or refresh or not 0 <= age < FRESH_S:
        try:
            raw = fetch(f"{BASE}/store.json", MAX_LIST)
            data = check(raw, data["number"] if data else 0)
            _write(file, raw)
            os.utime(file, (now, now))
        except StoreError as e:
            if data is None:
                raise
            problem = str(e)
    have = {m.get("repo_id"): m for m in installed(data_root)}
    games: List[Dict[str, Any]] = []
    for g in data["games"]:
        row = _row(g)
        if row is None:
            continue
        mine = have.get(row["repo_id"])
        if row["state"] != "live" and not mine:
            continue  # taken out of the store: only players who have it still see it
        row["installed"] = bool(mine)
        row["update"] = bool(
            mine and row["state"] == "live" and not row["needs_update"]
            and _newer(mine, row, g.get("sha256"))
        )  # fmt: skip
        games.append(row)
    return {
        "games": games,
        "number": data["number"],
        "updated": str(data.get("updated") or "")[:20],
        "offline": bool(problem),
        "problem": problem,
    }


def blocked(data_root: Path) -> Dict[str, str]:
    """AIs the team took back because something is wrong with them: repo_id -> why. ▶ Play refuses them."""
    data = _saved(data_root)
    return {
        str(g.get("repo")): str(g.get("why") or "")[:200]
        for g in (data or {}).get("games", [])
        if isinstance(g, dict) and g.get("state") == "blocked"
    }


def cover(sha: str, data_root: Path, fetch: Fetch = _fetch) -> Dict[str, str]:
    """One cover picture, from this PC if we have it. The name is the picture's own fingerprint."""
    if not isinstance(sha, str) or not _SHA256.match(sha):
        raise StoreError("that is not a cover from the game list")
    file = _folder(data_root) / "covers" / f"{sha}.jpg"
    try:
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise OSError("changed on disk")
    except OSError:
        raw = fetch(f"{BASE}/covers/{sha}.jpg", MAX_COVER)
        if hashlib.sha256(raw).hexdigest() != sha or raw[:3] != b"\xff\xd8\xff":
            raise StoreError("the cover does not match its fingerprint") from None
        _write(file, raw)
    return {"sha": sha, "image_b64": base64.b64encode(raw).decode()}
