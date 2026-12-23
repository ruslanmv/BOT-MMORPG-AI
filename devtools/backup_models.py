"""Back up every trained model on this machine to a PRIVATE Hugging Face dataset, so none is lost (owner, 2026-12-23:
"make sure all new models are uploaded to Hugging Face so we don't lose the trained models").

    HF_TOKEN=... python devtools/backup_models.py backup            # upload what is new (by sha256), update index.json
    HF_TOKEN=... python devtools/backup_models.py list              # what is backed up
    HF_TOKEN=... python devtools/backup_models.py restore SHA16 DIR  # get one model folder back

A model folder is any folder under the scanned roots that holds a weights file (*.pth / *.pt). Its weights and its
small manifest files (*.json up to 2 MB) are uploaded once per weights sha256 to models/<sha16>/ in the private
dataset ruslanmv/bot-mmorpg-ai-backups; index.json records every local path that had it, the game and the time.
Private ($0, free storage), never public: publishing still goes only through model_publish / admin.py approve.
Works on the cloud sandbox and on the owner's Windows PC (run it with devtools/windows_pc/hf_ipv4.py there).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import socket
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATASET = "ruslanmv/bot-mmorpg-ai-backups"
ROOTS = (".dev-data",)  # everything we make lives here (environments are skipped)
WEIGHTS = ("*.pth", "*.pt")
SKIP_PARTS = {"site-packages", "venv", ".venv", "node_modules", "__pycache__"}
MAX_JSON = 2 * 1024 * 1024


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_models(roots=ROOTS, base: Path = REPO) -> list:
    """Every weights file under the roots (skipping environments), with its folder's manifests. Pure: tests call it."""
    out = []
    for r in roots:
        root = Path(r) if Path(r).is_absolute() else base / r
        if not root.is_dir():
            continue
        for pattern in WEIGHTS:
            for w in root.rglob(pattern):
                if any(
                    part in SKIP_PARTS or part.startswith("venv-") for part in w.parts
                ):
                    continue
                if not w.is_file() or w.stat().st_size < 1024:
                    continue
                manifests = sorted(
                    p for p in w.parent.glob("*.json") if p.stat().st_size <= MAX_JSON
                )
                try:
                    rel = w.relative_to(base).as_posix()
                except ValueError:  # an extra folder outside the repository (--root), e.g. E:/botmmo-models
                    rel = (
                        Path(".dev-data") / "extra" / root.name / w.relative_to(root)
                    ).as_posix()
                parts = Path(rel).parts
                game = next((p for p in parts if p.startswith("autoteach-")), "")
                if not game:  # e.g. .dev-data/sims/runs/mdp/pilot-r0 -> "runs/mdp"
                    game = (
                        "/".join(parts[2:4])
                        if len(parts) > 3
                        else (parts[2] if len(parts) > 2 else "")
                    )
                out.append(
                    {"weights": w, "manifests": manifests, "rel": rel, "game": game}
                )
    return out


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def _index(api) -> dict:
    from huggingface_hub import hf_hub_download

    try:
        return json.loads(
            Path(
                hf_hub_download(DATASET, "index.json", repo_type="dataset")
            ).read_text()
        )
    except Exception:  # noqa: BLE001 - first run: no index yet
        return {"schema": "model-backups.v1", "models": {}}


def backup(a) -> dict:
    api = _api()
    api.create_repo(DATASET, repo_type="dataset", private=True, exist_ok=True)
    index = _index(api)
    host = a.host or socket.gethostname()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    new, seen_paths = 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for m in find_models(ROOTS + tuple(a.root or ())):
            s = sha256(m["weights"])[:16]
            entry = index["models"].setdefault(
                s,
                {
                    "sha256_16": s,
                    "game": m["game"],
                    "files": [],
                    "seen_at": [],
                    "backed_up": None,
                },
            )
            where = f"{host}:{m['rel']}"
            if where not in entry["seen_at"]:
                entry["seen_at"].append(where)
                seen_paths += 1
            if entry["backed_up"]:
                continue
            d = stage / "models" / s
            if d.exists():
                continue
            d.mkdir(parents=True)
            for f in [m["weights"], *m["manifests"]]:
                shutil.copyfile(f, d / f.name)
            entry["files"] = sorted(p.name for p in d.iterdir())
            entry["backed_up"] = now
            new += 1
        (stage / "index.json").write_text(json.dumps(index, indent=1))
        if a.dry_run:
            return {
                "new_models": new,
                "new_paths": seen_paths,
                "total": len(index["models"]),
                "dry_run": True,
            }
        api.upload_folder(repo_id=DATASET, repo_type="dataset", folder_path=str(stage),
                          commit_message=f"backup from {host}: {new} new model(s)")  # fmt: skip
    return {
        "new_models": new,
        "new_paths": seen_paths,
        "total": len(index["models"]),
        "dataset": DATASET,
        "private": True,
    }


def restore(a) -> None:
    from huggingface_hub import snapshot_download

    p = snapshot_download(
        DATASET,
        repo_type="dataset",
        allow_patterns=[f"models/{a.sha}/*"],
        local_dir=a.dir,
    )
    print(json.dumps({"restored": str(Path(p) / "models" / a.sha)}))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup")
    b.add_argument(
        "--host", help="name recorded in the index (default: this computer's name)"
    )
    b.add_argument("--dry-run", action="store_true")
    b.add_argument(
        "--root",
        action="append",
        help="also back up models in this folder (absolute path, e.g. E:/botmmo-models); repeatable",
    )
    sub.add_parser("list")
    r = sub.add_parser("restore")
    r.add_argument("sha")
    r.add_argument("dir")
    a = ap.parse_args(argv)
    if a.cmd == "backup":
        print(json.dumps(backup(a)))
    elif a.cmd == "list":
        idx = _index(_api())
        for s, e in sorted(idx["models"].items(), key=lambda kv: kv[1]["game"]):
            print(s, e["game"], e["backed_up"], len(e["seen_at"]), "path(s)")
    else:
        restore(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
