"""Private Hugging Face storage for neural players. No public release operations.

Use a clean checkout of the existing private backup dataset. The staging
command deliberately leaves commit and push to the authorized operator.
Fetch reads a pinned revision, checks every public-facing byte locally, and
installs the data pair in an empty preview slot, without downloading Python.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request

from bot_mmorpg.plugins.gameplay import neural_preview
from devtools.backup_models import DATASET
from devtools.play import neural_release as release, neural_students as run

STORE = f"https://huggingface.co/datasets/{DATASET}"
API = f"https://huggingface.co/api/datasets/{DATASET}"
ARTIFACTS = (
    "student.json",
    "training.json",
    "freeze.json",
    "development.json",
    "dev.jsonl",
    "report.json",
    "trials.jsonl",
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The small metadata API requires no third-party redirect."""

    def redirect_request(self, *args, **kwargs):
        return None


def private_head():
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise ValueError("private backup needs HF_TOKEN")
    req = urllib.request.Request(API, headers={"Authorization": "Bearer " + token})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as res:
        data = json.load(res)
    if (
        data["id"] != DATASET
        or data["private"] is not True
        or not re.fullmatch("[0-9a-f]{40}", data["sha"])
    ):
        raise ValueError("expected the private backup dataset")
    return data["sha"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def prepare(game, source, repo):
    """Write one complete archival folder or add evaluation to a prior backup."""
    head = private_head()
    if (
        git(repo, "remote", "get-url", "origin").removesuffix(".git") != STORE
        or git(repo, "remote", "get-url", "--push", "origin").removesuffix(".git")
        != STORE
        or git(repo, "rev-parse", "HEAD") != head
        or git(repo, "status", "--porcelain")
    ):
        raise ValueError("use a clean, up-to-date private dataset checkout")
    path = repo / "index.json"
    if path.is_symlink() or (repo / "models").is_symlink():
        raise ValueError("unexpected archive link")
    index = run.read(path)
    if index.get("schema") != "model-backups.v1" or not isinstance(
        index.get("models"), dict
    ):
        raise ValueError("bad backup index")
    weights = source / "student.json"
    model = run.read(weights)
    run.neural_player.Player(game, model)
    digest = run.sha(weights)
    training = run.read(source / "training.json")
    if training["weights_sha256"] != digest or training["game"] != game:
        raise ValueError("wrong training report")
    key = digest[:16]
    target = repo / "models" / key
    entry = index["models"].get(key)
    if entry is not None and (
        entry.get("sha256") != digest
        or entry.get("game") != game
        or not target.is_dir()
    ):
        raise ValueError("backup collision or checkout missing archived files")
    if (entry is None and target.exists()) or target.is_symlink():
        raise ValueError("unexpected existing folder")
    files = {}
    for name in ARTIFACTS:
        src = source / name
        if not src.exists():
            continue
        if (
            src.is_symlink()
            or not src.is_file()
            or src.stat().st_size > 4 * 1024 * 1024
        ):
            raise ValueError("invalid input for private backup")
        raw = src.read_bytes()
        dest = target / name
        if dest.is_symlink() or (dest.exists() and dest.read_bytes() != raw):
            raise ValueError("refusing to replace previous evidence")
        files[name] = raw
    if entry and not set(entry["files"]).issubset(files):
        raise ValueError("incomplete backup source")
    if entry and set(entry["files"]) == set(files):
        return key
    target.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        dest = target / name
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(raw)
    index["models"][key] = dict(
        sha256_16=key,
        sha256=digest,
        game=game,
        files=sorted(files),
        seen_at=[f"factory:neural/{game}/student.json"],
        backed_up=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    )
    tmp = repo / "index.json.tmp"
    run.write_once(tmp, index)
    tmp.replace(path)
    return key


def fetch(game, revision, root):
    """Only download locally approved weights and report blobs, capped at 4 MiB."""
    if game not in neural_preview.PINS or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("need a reviewed neural player and immutable revision")
    private_head()
    # Use the Hub client for authenticated redirects and caching. Never import
    # a model repository, unpickle data or fetch the entire private dataset.
    from huggingface_hub import hf_hub_download

    key = neural_preview.PINS[game][0][:16]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "candidate"
        folder.mkdir()
        for name in release.FILES:
            src = Path(
                hf_hub_download(
                    DATASET,
                    f"models/{key}/{name}",
                    repo_type="dataset",
                    revision=revision,
                )
            )
            if src.stat().st_size > 4 * 1024 * 1024:
                raise ValueError("oversized file")
            (folder / name).write_bytes(src.read_bytes())
        return release.install_pair(game, folder, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    backup = cmd.add_parser("prepare")
    backup.add_argument("game", choices=run.GAMES)
    backup.add_argument("source", type=Path)
    backup.add_argument("checkout", type=Path)
    download = cmd.add_parser("fetch")
    download.add_argument("game", choices=run.GAMES)
    download.add_argument("revision")
    download.add_argument("--data-root", type=Path, required=True)
    a = parser.parse_args()
    if a.command == "prepare":
        print(prepare(a.game, a.source, a.checkout))
    else:
        print(fetch(a.game, a.revision, a.data_root))


if __name__ == "__main__":
    main()
