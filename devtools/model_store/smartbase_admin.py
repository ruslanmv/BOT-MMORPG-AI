"""Admin-only: publish and approve AutoTeach Smart Bases (development only, never shipped).

Smart Bases are kept apart from playable models everywhere: repos are named
``smartbase-<family>-<network>``, tagged ``bot-mmorpg-ai-base`` (never
``bot-mmorpg-ai``), and approved in ``approved-bases.json``, which today's app never
reads. Repos are created PRIVATE; the owner makes them public.

    python devtools/model_store/smartbase_admin.py publish .dev-data/sims/smartbase/store/smartbase-racing-mobilenet/v1
    python devtools/model_store/smartbase_admin.py approve ruslanmv/smartbase-racing-mobilenet
    python devtools/model_store/smartbase_admin.py list

Licence Apache-2.0, author Ruslan Magana Vsevolodovna (ruslanmv.com).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from bot_mmorpg.plugins.ai_training import signing  # noqa: E402
from bot_mmorpg.plugins.ai_training.smartbase import cache, registry  # noqa: E402
from bot_mmorpg.plugins.ai_training.smartbase.schemas import (  # noqa: E402
    AUTHOR,
    LICENSE,
    MANIFEST,
    WEIGHTS,
)

ADMIN = "ruslanmv"
LIST_REPO = f"{ADMIN}/bot-mmorpg-ai-approved"
LIST_FILE = "approved-bases.json"
TAGS = [registry.BASE_TAG, "smartbase", "autoteach", "research"]


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def card(man: dict) -> str:
    rows = "\n".join(
        f"| {s['game']} | {s['license']} | [{s['official_site']}]({s['official_site']}) | {s['pictures']} |"
        for s in man["sources"]
    )
    bench = man.get("benchmark") or {}
    front = "\n".join(
        ["---", f"license: {LICENSE}", "library_name: pytorch", "tags:"]
        + [f"- {t}" for t in TAGS]
        + ["---"]
    )
    return f"""{front}

# AutoTeach Smart Base · {man["family"]} ({man["version"]})

A general starting point ("eyes") for training new
[BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) AutoTeach models for
**{man["family"]}** games. It is **not** a playable model and answers nothing by
itself; AutoTeach adds a new answer layer for each game and tests the result.

- Network: {man["architecture"]} feature layers, input {man["preprocessing"]["input_shape"]} RGB, x/255
- Weights: `{WEIGHTS}` (SHA-256 `{man["weights_sha256"]}`)
- Licence: **Apache-2.0**. Author: **{AUTHOR}**

## Learned from (free games; no game files included)

| Game | Game licence | Official site | Pictures |
|---|---|---|---|
{rows}

## Measured

```json
{json.dumps(bench, indent=1)}
```
"""


def publish(a) -> None:
    folder = Path(a.folder)
    man = cache.read_checked(folder)
    repo_id = f"{ADMIN}/{man['id']}"
    api = _api()
    api.create_repo(repo_id, repo_type="model", private=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "README.md").write_text(card(man), encoding="utf-8")
        for name in (MANIFEST, WEIGHTS):
            (Path(tmp) / name).write_bytes((folder / name).read_bytes())
        api.upload_folder(
            folder_path=tmp,
            repo_id=repo_id,
            commit_message=f"Smart Base {man['family']} {man['version']}",
        )
    print(f"published {repo_id} {man['version']} (private)")


def _read_list() -> dict:
    from huggingface_hub import hf_hub_download

    try:
        return json.loads(
            Path(hf_hub_download(LIST_REPO, LIST_FILE, repo_type="dataset")).read_text()
        )
    except Exception:  # noqa: BLE001 -- first run: no list yet
        return {"bases": []}


def approve(a) -> None:
    from huggingface_hub import hf_hub_download

    api = _api()
    info = api.model_info(a.repo_id)
    with tempfile.TemporaryDirectory() as tmp:
        for name in (MANIFEST, WEIGHTS):
            hf_hub_download(a.repo_id, name, revision=info.sha, local_dir=tmp)
        man = cache.read_checked(Path(tmp))  # the same checks the app runs
        msha = hashlib.sha256((Path(tmp) / MANIFEST).read_bytes()).hexdigest()
    if f"{ADMIN}/{man['id']}" != a.repo_id:
        raise SystemExit("manifest id does not match the repo name")
    data = _read_list()
    data["bases"] = [b for b in data.get("bases", []) if b.get("repo_id") != a.repo_id]
    data["bases"].append(
        {
            "repo_id": a.repo_id,
            "family": man["family"],
            "version": man["version"],
            "revision": info.sha,
            "weights_sha256": man["weights_sha256"],
            "manifest_sha256": msha,
            "license": LICENSE,
            "approved_at": time.strftime("%Y-%m-%d", time.gmtime()),
        }
    )
    data["bases"].sort(key=lambda b: b["repo_id"])
    data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    data["about"] = (
        "AutoTeach Smart Bases (training starting points, not playable models)."
    )
    if a.key:
        secret = bytes.fromhex(Path(a.key).read_text().strip())
        body = json.dumps(data["bases"], sort_keys=True, separators=(",", ":")).encode()
        data["key_id"] = signing.key_id(signing.public_key(secret))
        data["signature"] = signing.sign(secret, body).hex()
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / LIST_FILE
        f.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        api.upload_file(
            path_or_fileobj=str(f),
            path_in_repo=LIST_FILE,
            repo_id=LIST_REPO,
            repo_type="dataset",
            commit_message="Update approved Smart Bases (BOT-MMORPG-AI admin)",
        )
    print(
        f"approved {a.repo_id} {man['version']} (weights {man['weights_sha256'][:12]}…)"
    )


def show(_a) -> None:
    print(json.dumps(_read_list(), indent=2))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("publish").add_argument("folder")
    ap = sub.add_parser("approve")
    ap.add_argument("repo_id")
    ap.add_argument("--key", help="file with the admin's hex Ed25519 secret (optional)")
    sub.add_parser("list")
    a = p.parse_args(argv)
    {"publish": publish, "approve": approve, "list": show}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
