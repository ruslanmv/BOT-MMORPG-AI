"""Build and publish the online game list the app shows (docs/online-store-design.md). Admin only, never shipped.

    python devtools/model_store/admin.py store-publish                 # build, check, show what changes
    python devtools/model_store/admin.py store-publish --upload        # the same, then put it online

Texts and covers come from docs/games/catalog.json, versions and fingerprints from the approved list. An AI that
is not on the approved list is "internet only" (the owner's premium rule): it is never in this list. The list and
new covers go online in one commit, and are read back afterwards.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from bot_mmorpg.plugins.ai_training import signing, store, store_index  # noqa: E402

SITE = "https://ruslanmv.com/BOT-MMORPG-AI/games.html#game="
SIZE = (480, 270)


def cover(src: Path) -> bytes:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    (w, h), (tw, th) = im.size, SIZE
    scale = max(tw / w, th / h)  # fill, then centre-crop to 16:9
    im = im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    out = io.BytesIO()
    im.crop((x, y, x + tw, y + th)).save(out, "JPEG", quality=80, optimize=True, progressive=True)
    return out.getvalue()


def build(
    catalog: List[Dict[str, Any]],
    approved: Dict[str, Dict[str, Any]],
    found: List[Dict[str, Any]],
    number: int,
    docs: Path = REPO / "docs",
) -> Tuple[Dict[str, Any], Dict[str, bytes], List[str]]:
    """Returns the list, its covers (fingerprint -> picture) and everything that needs a look."""
    texts = {g.get("repo"): g for g in catalog if g.get("repo")}
    games, covers, notes = [], {}, []
    for m in found:
        entry = approved.get(m["repo_id"])
        if not entry:
            continue
        g = texts.get(m["repo_id"])
        if g is None:
            notes.append(f"{m['repo_id']}: approved, but not in docs/games/catalog.json")
            g = {}
        pic = docs / g["cover"] if g.get("cover") else None
        sha = ""
        if pic and pic.is_file():
            raw = cover(pic)
            sha = hashlib.sha256(raw).hexdigest()
            covers[sha] = raw
        else:
            notes.append(f"{m['repo_id']}: no cover")
        bot, play = m["package"] == "bot", m["kind"] == "runnable"
        if g.get("featured") and not g.get("tutorial"):
            notes.append(f"{m['repo_id']}: featured, but it has no tutorial with sound")
        games.append(
            {
                "id": g.get("id") or m["repo_id"].split("/")[1],
                "title": g.get("title") or m["title"],
                "game": m["game"],
                "genre": g.get("genre") or m["genre"],
                "tags": (g.get("tags") or [])[:8],
                "line": g.get("card_line") or m["summary"],
                "score": g.get("score_line") or m["score"],
                "license": m["license"],
                "kind": m["kind"],
                "package": m["package"],
                "audience": m["audience"],
                "place": "app",
                "state": entry.get("state") or "live",
                "why": entry.get("why") or "",
                "featured": g.get("featured") or 0,
                "added": entry.get("approved_at") or "",
                "repo": m["repo_id"],
                "revision": entry.get("revision") or "",
                "sha256": entry["weights_sha256"],
                "cover": sha,
                "site": (g.get("links") or {}).get("game") or "",
                "video": SITE + g["id"] if g.get("tutorial") else "",
                "needs": ["bot.v1" if bot else "play.v1" if play else "watch.v1"],
            }
        )  # fmt: skip
    for repo in sorted(set(approved) - {x["repo"] for x in games}):
        notes.append(f"{repo}: approved, but Hugging Face does not list it")
    for x in games:
        if store_index._row(x) is None:
            notes.append(f"{x['repo']}: the app would not show this entry")
    games.sort(key=lambda x: x["id"])
    data = {
        "schema": store_index.SCHEMA,
        "number": number,
        "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "games": games,
    }
    return data, covers, notes


def changes(old: Optional[Dict[str, Any]], new: Dict[str, Any]) -> Dict[str, List[str]]:
    a = {g["repo"]: g for g in (old or {}).get("games", [])}
    b = {g["repo"]: g for g in new["games"]}
    return {
        "new": sorted(set(b) - set(a)),
        "changed": sorted(r for r in set(a) & set(b) if a[r] != b[r]),
        "removed": sorted(set(a) - set(b)),
    }


def sign(data: Dict[str, Any], key_file: Optional[str]) -> None:
    if key_file:
        secret = bytes.fromhex(Path(key_file).read_text().strip())
        data["key_id"] = signing.key_id(signing.public_key(secret))
        data["signature"] = signing.sign(secret, store_index.body(data)).hex()


def publish(a, api, list_repo: str, fetch: Callable[[str, int], bytes] = store._fetch) -> Dict[str, List[str]]:
    try:
        old = store_index.check(fetch(f"{store_index.BASE}/store.json", store_index.MAX_LIST))
    except store.StoreError as e:
        if "not found" not in str(e):
            raise SystemExit(f"could not read the list that is online now: {e}") from e
        old = None
    approved = store.approved_list(fetch)
    if not approved:
        raise SystemExit("the approved list is empty or could not be read; nothing was changed")
    catalog = json.loads((REPO / "docs/games/catalog.json").read_text(encoding="utf-8"))["games"]
    number = (old["number"] if old else 0) + 1
    data, covers, notes = build(catalog, approved, store.search(fetch=fetch, include_dev=True), number)
    sign(data, a.key)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    store_index.check(raw, number)  # exactly what every player's app will do
    diff = changes(old, data)
    out = Path(a.out)
    (out / "covers").mkdir(parents=True, exist_ok=True)
    (out / "store.json").write_bytes(raw)
    for sha, pic in covers.items():
        (out / "covers" / f"{sha}.jpg").write_bytes(pic)
    print(f"list {number}: {len(data['games'])} AIs, {len(raw) // 1024} KB, {len(covers)} covers ({sum(map(len, covers.values())) // 1024} KB)")
    for what, repos in diff.items():
        print(f"  {what}: {len(repos)}", ", ".join(r.split('/')[1] for r in repos[:12]))
    for n in notes:
        print("  look at:", n)
    if not a.upload:
        print(f"Nothing was put online. The files are in {out}. Add --upload after the owner's yes.")
        return diff
    from huggingface_hub import CommitOperationAdd

    ops = [CommitOperationAdd("store/v1/store.json", raw)]
    ops += [CommitOperationAdd(f"store/v1/covers/{sha}.jpg", pic) for sha, pic in covers.items()]
    api.create_commit(list_repo, ops, repo_type="dataset", commit_message=f"Game list {number}")
    if fetch(f"{store_index.BASE}/store.json", store_index.MAX_LIST) != raw:
        raise SystemExit("uploaded, but the list online is not the same yet: check it again in a minute")
    print("online and read back: the same file")
    return diff
