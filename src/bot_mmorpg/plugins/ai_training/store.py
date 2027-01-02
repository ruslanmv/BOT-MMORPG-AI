"""Model Store: find ready-made AutoTeach models on Hugging Face and add them to ModelHub.

Compatible models follow one naming rule so anyone can publish them: a public
Hugging Face model repo whose name starts with ``autoteach-`` (for example
``someone/autoteach-flare-screens``) and that carries the tag ``bot-mmorpg-ai``.
Only those are listed, from any uploader.

Approved models: the admin keeps a list (``approved.json`` in the Hugging Face
dataset ``ruslanmv/bot-mmorpg-ai-approved``, writable only by the admin account)
of repo ids and the SHA-256 of their exact weights. A model is shown as approved
only when it is on that list AND the downloaded weights match the listed hash.
Everything else is "community": still listed and installable, but only after the
player confirms that it is not approved or signed by BOT-MMORPG-AI and that they
install it at their own risk. If ``signing.TRUSTED_KEYS`` is set, the list must
also carry a valid admin signature. For runnable packages, use the admin's
pinned revision for the card, files and play instructions. A download fetches
``model.pth`` and ``student_manifest.json`` from one exact revision, checks the
weights' SHA-256 and loads them with ``torch.load(weights_only=True)`` or
the Crafter player's JSON reader before anything is kept. The store registers
the model in ModelHub as a *testing* candidate
(never activated). The only host contacted is huggingface.co.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import export as ex

HF_BASE = "https://huggingface.co"
TAG = "bot-mmorpg-ai"
PREFIX = "autoteach-"  # repo name prefix of every compatible model
SUPPORTED_BUNDLE_VERSIONS = (1,)
GENRES = (
    "driving",
    "racing",
    "rpg",
    "mmorpg",
    "shooter",
    "strategy",
    "sports",
    "puzzle",
    "other",
)
MAX_EXAMPLE_BYTES = 1024 * 1024
MAX_TRY_BYTES = 8 * 1024 * 1024
COMMUNITY_NOTICE = (
    "This model is not approved or signed by BOT-MMORPG-AI. It was made by someone "
    "else; you install it at your own risk and BOT-MMORPG-AI is not responsible for it. "
    "The app still checks the file and loads it safely."
)
APPROVED_URL = (
    f"{HF_BASE}/datasets/ruslanmv/bot-mmorpg-ai-approved/resolve/main/approved.json"
)
REQUIRED = ("model.pth", "student_manifest.json")
# Runnable bot packages (hand-written bots, no weights): the frozen bot code + its play manifest. The app only stores and
# checks them (sha256 against the manifest and the approved list); it never runs the bot code.
BOT_REQUIRED = ("play_manifest.json", "bot.zip")
MAX_BOT_UNZIPPED = 20 * 1024 * 1024
MAX_BOT_FILES = 200
MAX_BYTES = {
    "bot.zip": 10 * 1024 * 1024,
    "model.pth": 200 * 1024 * 1024,
    "student_manifest.json": 1024 * 1024,
    "play_manifest.json": 1024 * 1024,  # runnable play packages only (optional)
}
MAX_API_BYTES = 4 * 1024 * 1024
TIMEOUT_S = 30.0
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")

Fetch = Callable[[str, int], bytes]


class StoreError(Exception):
    """Shown to the player as is."""


class CommunityNotAccepted(StoreError):
    """A community (not approved) model needs the player's explicit OK first."""


def _fetch(url: str, max_bytes: int) -> bytes:
    if not url.startswith(HF_BASE + "/"):
        raise StoreError("the Model Store only talks to huggingface.co")
    req = urllib.request.Request(
        url, headers={"User-Agent": "BOT-MMORPG-AI-ModelStore/1"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 -- fixed https host
            data = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise StoreError(
                "not found on Hugging Face (it may have been removed)"
            ) from e
        raise StoreError(f"Hugging Face answered HTTP {e.code}; try again later") from e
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


def compatible_name(repo_id: str) -> bool:
    """owner/autoteach-<something>: the naming rule for models this app can load."""
    return bool(_REPO.match(repo_id or "")) and repo_id.split("/", 1)[1].startswith(
        PREFIX
    )


def _example_file(files) -> str:
    for f in ("example.jpg", "example.png", "example.jpeg", "example.webp"):
        if f in files:
            return f
    return ""


def _card(m: Dict[str, Any]) -> Dict[str, Any]:
    card = m.get("cardData") or {}
    files = {s.get("rfilename") for s in m.get("siblings") or []}
    name = m["id"].split("/", 1)[1]
    genre = str(card.get("game_genre") or "").lower()
    return {
        "genre": genre if genre in GENRES else "other",
        "example": _example_file(files),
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
        "ready": all(f in files for f in REQUIRED) or is_bot_package(files),
        "package": "bot" if is_bot_package(files) else "model",
    }


def is_bot_package(files) -> bool:
    """A runnable bot package: bot code + play manifest and no model weights."""
    return all(f in files for f in BOT_REQUIRED) and "model.pth" not in files


DEV_TAG = (
    "dev-test-world"  # retro test worlds that tune the algorithms; not for players
)
AUDIENCES = ("public", "dev")


def audience_of(card: Dict[str, Any], entry: Optional[Dict[str, Any]]) -> str:
    """public, dev (developer test worlds, hidden from players by default) or community."""
    if entry:
        return entry.get("audience") if entry.get("audience") in AUDIENCES else "public"
    return "dev" if DEV_TAG in (card.get("tags") or []) else "community"


def approved_list(fetch: Fetch = _fetch) -> Dict[str, Dict[str, Any]]:
    """repo_id -> entry from the admin's approved list; {} if it can't be read."""
    from . import signing

    try:
        data = _json(fetch, APPROVED_URL)
    except StoreError:
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        return {}
    if (
        signing.TRUSTED_KEYS
    ):  # when the admin has a key, an unsigned list counts for nothing
        sig, kid = data.get("signature"), data.get("key_id")
        body = json.dumps(
            data.get("models"), sort_keys=True, separators=(",", ":")
        ).encode()
        pub = signing.TRUSTED_KEYS.get(str(kid))
        if not (
            isinstance(sig, str)
            and pub
            and signing.verify(bytes.fromhex(pub), body, bytes.fromhex(sig))
        ):
            return {}
    out = {}
    for e in data["models"]:
        if (
            isinstance(e, dict)
            and isinstance(e.get("repo_id"), str)
            and isinstance(e.get("weights_sha256"), str)
        ):
            out[e["repo_id"]] = e
    return out


KINDS = ("watch", "runnable")


def kind_of(entry: Optional[Dict[str, Any]]) -> str:
    """ "runnable" only for an approved play package (the AI really plays); every other model is "watch"."""
    return (
        "runnable"
        if isinstance(entry, dict) and entry.get("kind") == "runnable"
        else "watch"
    )


def search(
    query: str = "", fetch: Fetch = _fetch, include_dev: bool = False
) -> List[Dict[str, Any]]:
    """Models tagged bot-mmorpg-ai, best first. Developer test-world models are left
    out unless include_dev (the admin marks them "dev" on the approved list)."""
    # Leave room for 100 players alongside watch models and test worlds. Keep
    # the request and its response bounded (MAX_API_BYTES).
    params = {"filter": TAG, "full": "true", "cardData": "true", "limit": "250"}
    q = (query or "").strip()[:60]
    if q:
        params["search"] = q
    data = _json(fetch, f"{HF_BASE}/api/models?{urllib.parse.urlencode(params)}")
    approved = approved_list(fetch)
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
        if not isinstance(m.get("id"), str) or not compatible_name(m["id"]):
            continue
        c = _card(m)
        if c["ready"]:
            c["approved"] = c["repo_id"] in approved
            c["audience"] = audience_of(
                {"tags": m.get("tags")}, approved.get(c["repo_id"])
            )
            if c["audience"] == "dev" and not include_dev:
                continue
            c["kind"] = kind_of(approved.get(c["repo_id"]))
            out.append(c)
    return sorted(
        out,
        key=lambda c: (not c["approved"], -c["downloads"], -c["likes"], c["repo_id"]),
    )


def _store_dir(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "store"


def _model_info(
    repo_id: str, fetch: Fetch
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Resolve the card and the download against one approval snapshot."""

    if not isinstance(repo_id, str) or not _REPO.match(repo_id):
        raise StoreError(
            "that does not look like a Hugging Face model name (owner/name)"
        )
    if not compatible_name(repo_id):
        raise StoreError(
            f"compatible model names start with '{PREFIX}' (owner/{PREFIX}...)"
        )
    entry = approved_list(fetch).get(repo_id)
    url = f"{HF_BASE}/api/models/{repo_id}"
    # A new HEAD can reuse approved weights with a different play manifest.
    # Older approvals without a revision retain their hash-only check.
    pin = None
    if entry and kind_of(entry) == "runnable" and "revision" in entry:
        pin = entry["revision"]
        if not isinstance(pin, str) or not _SHA.fullmatch(pin):
            raise StoreError("the approved player revision is invalid")
        url += f"/revision/{pin}"
    info = _json(fetch, url)
    if not isinstance(info, dict) or info.get("private"):
        raise StoreError("model not found")
    if pin and (info.get("id") != repo_id or info.get("sha") != pin):
        raise StoreError("Hugging Face did not return the approved player revision")
    if TAG not in (info.get("tags") or []):
        raise StoreError(f"only models tagged '{TAG}' can be added from the store")
    return info, entry


def details(repo_id: str, fetch: Fetch = _fetch) -> Dict[str, Any]:
    """Card fields + the model's labels and scores + its example picture (base64)."""
    import base64

    info, entry = _model_info(repo_id, fetch)
    sha = str(info.get("sha") or "")
    if not _SHA.fullmatch(sha):
        raise StoreError("Hugging Face did not say which version to show")
    files = {s.get("rfilename") for s in info.get("siblings") or []}
    out = _card(info)
    if is_bot_package(files):
        return _bot_details(repo_id, sha, out, entry, info, fetch)
    url = f"{HF_BASE}/{repo_id}/resolve/{sha}/student_manifest.json"
    try:
        man = json.loads(fetch(url, MAX_BYTES["student_manifest.json"]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise StoreError("the model's manifest could not be read") from e
    metrics = man.get("metrics") or {}
    cand = metrics.get("candidate") or {}
    base = metrics.get("baseline_majority") or metrics.get("baseline_random") or {}
    baseline_label = "Guessing"
    # The play test measures success against the strongest tested controller.
    # Leave picture scores and unrelated metrics alone.
    if "success_rate" in cand:
        base = {}
        for key, result in metrics.items():
            if not key.startswith("baseline_") or not isinstance(result, dict):
                continue
            rate = result.get("success_rate")
            if type(rate) not in (int, float) or not 0 <= rate <= 1:
                continue
            if rate > base.get("success_rate", -1):
                base = result
                baseline_label = {
                    "baseline_blind": "Blind gatherer",
                    "baseline_random": "Guessing",
                }.get(key, "Baseline")
    size = next(
        (
            int(s.get("size") or 0)
            for s in info.get("siblings") or []
            if s.get("rfilename") == "model.pth"
        ),
        0,
    )
    out.update(
        classes=[str(c) for c in (man.get("label_schema") or {}).get("classes", [])][
            :32
        ],
        architecture=str(man.get("architecture") or ""),
        input_shape=(man.get("preprocessing") or {}).get("input_shape"),
        compatible=man.get("bundle_version") in SUPPORTED_BUNDLE_VERSIONS,
        test={
            "metric": "success_rate" if "success_rate" in cand else "macro_f1",
            "candidate": cand.get("success_rate", cand.get("macro_f1")),
            "baseline": base.get("success_rate", base.get("macro_f1")),
            "baseline_label": baseline_label,
            # success_rate counts test runs (episodes); macro_f1 counts pictures (samples)
            "samples": cand.get("episodes")
            if "success_rate" in cand
            else cand.get("samples"),
        },
        size_bytes=size or None,
        revision=sha,
        # listed by the admin and the listed hash is this exact file's hash
        approved=bool(entry)
        and entry.get("weights_sha256") == man.get("weights_sha256"),
        example_b64="",
        example_type="",
    )
    ex_file = _example_file(files)
    if ex_file:
        try:
            raw = fetch(
                f"{HF_BASE}/{repo_id}/resolve/{sha}/{ex_file}", MAX_EXAMPLE_BYTES
            )
            out["example_b64"] = base64.b64encode(raw).decode()
            out["example_type"] = {"png": "image/png", "webp": "image/webp"}.get(
                ex_file.rsplit(".", 1)[1], "image/jpeg"
            )
        except StoreError:
            pass  # the details still work without the picture
    return out


def _bot_manifest(repo_id: str, sha: str, fetch: Fetch) -> Dict[str, Any]:
    url = f"{HF_BASE}/{repo_id}/resolve/{sha}/play_manifest.json"
    try:
        man = json.loads(fetch(url, MAX_BYTES["play_manifest.json"]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise StoreError("the bot's play manifest could not be read") from e
    bot = man.get("bot") if isinstance(man.get("bot"), dict) else {}
    if (
        man.get("schema") != "play-package.v1"
        or man.get("kind") != "runnable"
        or man.get("package") != "bot"
        or not re.fullmatch(r"[0-9a-f]{64}", str(bot.get("sha256") or ""))
    ):
        raise StoreError("this is not a bot package the app understands")
    return man


def _bot_details(repo_id, sha, out, entry, info, fetch) -> Dict[str, Any]:
    man = _bot_manifest(repo_id, sha, fetch)
    ev = man.get("evidence") or {}
    wins = ev.get("wins") or {}
    first = next(iter(wins.items()), None)  # the main (hardest) opponent comes first
    cand = None
    if first:
        try:
            w, n = (int(x) for x in str(first[1]).split("/"))
            cand = round(w / max(1, n), 4)
        except ValueError:
            cand = None
    size = next(
        (
            int(s.get("size") or 0)
            for s in info.get("siblings") or []
            if s.get("rfilename") == "bot.zip"
        ),
        0,
    )
    out.update(
        classes=[],
        architecture="bot (hand-written, scripted)",
        input_shape=None,
        compatible=True,
        test={
            "metric": "win_rate",
            "candidate": cand,
            "baseline": None,
            "samples": int(str(first[1]).split("/")[1]) if first else None,
            "opponent": str(first[0]).replace("_", " ") if first else "",
        },  # fmt: skip
        size_bytes=size or None,
        revision=sha,
        approved=bool(entry) and entry.get("weights_sha256") == man["bot"]["sha256"],
        example_b64="",
        example_type="",
    )
    return out


def _safe_unzip(zpath: Path, dest: Path) -> List[str]:
    """Unpack a bot zip without letting it write outside ``dest`` (no absolute paths, no '..', size limits)."""
    import zipfile

    names = []
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        if (
            len(infos) > MAX_BOT_FILES
            or sum(i.file_size for i in infos) > MAX_BOT_UNZIPPED
        ):
            raise StoreError("the bot package is too big")
        for i in infos:
            p = Path(i.filename)
            if (
                i.filename.startswith("/")
                or "\\" in i.filename
                or p.is_absolute()
                or ".." in p.parts
                or ":" in i.filename
            ):
                raise StoreError("the bot package has an unsafe file name")
        dest.mkdir(parents=True, exist_ok=True)
        for i in infos:
            if not i.is_dir():
                target = dest / i.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(i))
                names.append(i.filename)
    return names


def _download_bot(
    repo_id, sha, info, data_root, fetch, accept_community, entry
) -> Dict[str, Any]:
    man = _bot_manifest(repo_id, sha, fetch)
    if (man.get("evidence") or {}).get("verdict") != "PASS":
        raise StoreError("this bot's playing test did not pass")
    store = _store_dir(data_root)
    store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        bundle = Path(tmp) / "bundle"
        bundle.mkdir()
        raw = fetch(f"{HF_BASE}/{repo_id}/resolve/{sha}/bot.zip", MAX_BYTES["bot.zip"])
        digest = hashlib.sha256(raw).hexdigest()
        if digest != man["bot"]["sha256"]:
            raise StoreError("the bot file does not match its fingerprint")
        approved = bool(entry) and entry.get("weights_sha256") == digest
        if not approved and not accept_community:
            raise CommunityNotAccepted(COMMUNITY_NOTICE)
        (bundle / "bot.zip").write_bytes(raw)
        files = _safe_unzip(bundle / "bot.zip", bundle / "bot")
        (bundle / "play_manifest.json").write_text(
            json.dumps(man, indent=1), encoding="utf-8"
        )
        (bundle / "store_source.json").write_text(
            json.dumps(
                {
                    "repo_id": repo_id,
                    "revision": sha,
                    "page": f"{HF_BASE}/{repo_id}",
                    "license": (info.get("cardData") or {}).get("license"),
                    "approved": approved,
                    "kind": kind_of(entry) if approved else "watch",
                    "package": "bot",
                    "weights_sha256": digest,
                    "community_notice_accepted": not approved,
                    "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        keep = store / repo_id.replace("/", "__")
        if keep.exists():
            shutil.rmtree(keep)
        shutil.copytree(bundle, keep)
    return {
        "repo_id": repo_id,
        "revision": sha,
        "model_id": repo_id.split("/", 1)[1],
        "game_id": str(man.get("game_id") or ""),
        "classes": [],
        "modelhub_dir": str(keep),
        "status": "bot",
        "package": "bot",
        "files": files,
        "approved": approved,
        "already_installed": False,
    }


def try_image(repo_id: str, data_root: Path, image_bytes: bytes) -> Dict[str, Any]:
    """Run a downloaded model on one picture, on this PC. Returns label + confidences."""
    import io

    import numpy as np
    from PIL import Image

    if not compatible_name(repo_id):
        raise StoreError(f"compatible model names start with '{PREFIX}'")
    if not image_bytes or len(image_bytes) > MAX_TRY_BYTES:
        raise StoreError("choose a picture up to 8 MB")
    bundle = _store_dir(data_root) / repo_id.replace("/", "__")
    if (bundle / "bot.zip").is_file():
        raise StoreError(
            "this AI is a bot program: it plays the game by itself (see ▶ Play), not one picture"
        )
    if not (bundle / "student_manifest.json").is_file():
        raise StoreError("download this model first")
    try:
        model, man = ex.load_bundle(bundle)
    except Exception as e:  # noqa: BLE001
        raise StoreError(f"the downloaded model failed its safety check ({e})") from e
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:  # noqa: BLE001 -- any decoding problem
        raise StoreError("that file is not a picture we can read (PNG or JPG)") from e
    if man.get("architecture") in (
        "kart_pilot",
        "luanti_maze_explorer",
        "crafter_policy",
    ):
        raise StoreError(
            "this AI drives the game itself: press ▶ Play to watch it (one picture is not enough)"
        )
    if man.get("architecture") == "luanti_wood_eyes":
        raise StoreError(
            "this AI plays the game itself, one picture is not enough. The app can't play Luanti yet: "
            "the model's page shows how to run it"
        )
    import torch

    h, w = man["preprocessing"]["input_shape"][:2]
    x = np.asarray(img.resize((w, h)), np.float32) / 255.0
    with torch.no_grad():
        logits = model(torch.from_numpy(x).permute(2, 0, 1)[None])
        probs = torch.softmax(logits, dim=1)[0].tolist()
    ranked = sorted(zip(man["label_schema"]["classes"], probs), key=lambda t: -t[1])
    top = ranked[0][1]
    return {
        "label": ranked[0][0],
        "confidence": round(top, 4),
        "sure": "very sure"
        if top >= 0.8
        else "fairly sure"
        if top >= 0.5
        else "not sure",
        "scores": [{"label": c, "p": round(p, 4)} for c, p in ranked],
        "model_id": man["model_id"],
    }


def download(
    repo_id: str,
    data_root: Path,
    register_root: Optional[Path] = None,
    fetch: Fetch = _fetch,
    accept_community: bool = False,
) -> Dict[str, Any]:
    """Fetch, verify and register one model. Returns what was added to ModelHub."""
    info, entry = _model_info(repo_id, fetch)
    sha = str(info.get("sha") or "")
    if not _SHA.fullmatch(sha):
        raise StoreError("Hugging Face did not say which version to download")
    files = {s.get("rfilename") for s in info.get("siblings") or []}
    if is_bot_package(files):
        return _download_bot(
            repo_id, sha, info, Path(data_root), fetch, accept_community, entry
        )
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
            pre = json.loads(
                (bundle / "student_manifest.json").read_text(encoding="utf-8")
            )
        except ValueError as e:
            raise StoreError("the model's manifest could not be read") from e
        if pre.get("bundle_version") not in SUPPORTED_BUNDLE_VERSIONS:
            raise StoreError("this model was made for a different version of the app")
        try:
            _model, man = ex.load_bundle(bundle)  # hash check + weights_only load
        except Exception as e:  # noqa: BLE001 -- any failure means: do not keep it
            raise StoreError(f"the model failed its safety check ({e})") from e
        model_id, game_id = str(man["model_id"]), str(man["game_id"])
        if (
            "play_manifest.json" in files
        ):  # runnable play package: kept for ▶ Play (checked again there)
            url = f"{HF_BASE}/{repo_id}/resolve/{sha}/play_manifest.json"
            raw = fetch(url, MAX_BYTES["play_manifest.json"])
            try:
                json.loads(raw.decode("utf-8"))
            except ValueError as e:
                raise StoreError("the model's play manifest could not be read") from e
            (bundle / "play_manifest.json").write_bytes(raw)
        # Approved only if listed by the admin AND the list's hash is this exact file.
        approved = bool(entry) and entry.get("weights_sha256") == man["weights_sha256"]
        if not approved and not accept_community:
            raise CommunityNotAccepted(COMMUNITY_NOTICE)
        (bundle / "store_source.json").write_text(
            json.dumps(
                {
                    "repo_id": repo_id,
                    "revision": sha,
                    "page": f"{HF_BASE}/{repo_id}",
                    "license": (info.get("cardData") or {}).get("license"),
                    "approved": approved,
                    "kind": kind_of(entry) if approved else "watch",
                    "community_notice_accepted": not approved,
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
            if _other_weights(dest, man["weights_sha256"]):
                # an update: the older model stays in My models, the new one gets its own place
                name = f"{model_id}-{sha[:7]}"
                try:
                    dest = ex.register_candidate(bundle, register_root, game_id, name)
                    already = False
                except ex.ExportError:  # this very update was added before
                    dest = register_root / "trained_models" / game_id / name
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
        "approved": approved,
        "already_installed": already,
    }


def count_download(repo_id: str, fetch: Fetch = _fetch) -> None:
    """Hugging Face counts an AI's downloads by its ``config.json``. Asked for once after a finished download, from the
    page's newest version (an approved version may be older than the file). Says nothing about the player; never fails."""
    try:
        fetch(f"{HF_BASE}/{repo_id}/resolve/main/config.json", 20_000)
    except Exception:  # noqa: BLE001 -- a missing count must never disturb a player
        pass


def _other_weights(folder: Path, sha256: str) -> bool:
    try:
        man = json.loads((folder / "student_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return man.get("weights_sha256") != sha256


def installed(data_root: Path) -> List[Dict[str, Any]]:
    out = []
    store = _store_dir(data_root)
    if not store.is_dir():
        return out
    for d in sorted(store.iterdir()):
        src = d / "store_source.json"
        if src.is_file():
            try:
                got = json.loads(src.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(got, dict) and not got.get("weights_sha256"):
                try:  # a model's fingerprint is in the manifest beside it
                    man = json.loads(
                        (d / "student_manifest.json").read_text(encoding="utf-8")
                    )
                    got["weights_sha256"] = str(man.get("weights_sha256") or "")
                except (OSError, ValueError, AttributeError):
                    pass
            out.append(got)
    return out
