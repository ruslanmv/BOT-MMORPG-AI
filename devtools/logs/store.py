"""Raw logs live in a private Hugging Face dataset, not in git (owner, 2026-12-29). Git keeps the summary and the final proof.

    python devtools/logs/store.py put docs/my-game-results/practice.jsonl ...   # upload, then check each file by its content
    python devtools/logs/store.py get docs/my-game-results/practice.jsonl ...   # bring files back to the same place
    python devtools/logs/store.py list [docs/my-game-results]

In the dataset the files are in repo-archive/, below it with the same paths as in the project. Needs huggingface_hub and a token of the owner.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO, FOLDER = "ruslanmv/bot-mmorpg-ai-backups", "repo-archive/"


def git_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324


def inside(path: str) -> str:
    return (ROOT / path).resolve().relative_to(ROOT).as_posix()


def same(info, data: bytes) -> bool:
    """Is the file in the dataset exactly this one?"""
    if getattr(info, "lfs", None):
        return info.lfs.sha256 == hashlib.sha256(data).hexdigest()
    return info.blob_id == git_id(data)


def missing(api, paths) -> list[str]:
    there = {}
    for i in range(0, len(paths), 100):
        for f in api.get_paths_info(REPO, [FOLDER + p for p in paths[i : i + 100]], repo_type="dataset"):  # fmt: skip
            there[f.path[len(FOLDER) :]] = f
    return [
        p
        for p in paths
        if p not in there or not same(there[p], (ROOT / p).read_bytes())
    ]


def put(paths) -> int:
    from huggingface_hub import CommitOperationAdd, HfApi

    api = HfApi()
    if not api.dataset_info(REPO).private:
        raise SystemExit(f"{REPO} is not private: nothing uploaded")
    paths = sorted({inside(p) for p in paths})
    todo = missing(api, paths)
    if todo:
        api.create_commit(REPO, [CommitOperationAdd(FOLDER + p, str(ROOT / p)) for p in todo], commit_message=f"{len(todo)} logs", repo_type="dataset")  # fmt: skip
    left = missing(api, paths)
    print(f"{len(paths)} files, {len(todo)} new, {len(left)} not the same afterwards")
    for p in left:
        print("NOT SAFE:", p)
    return 1 if left else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["put", "get", "list"])
    ap.add_argument("paths", nargs="*")
    a = ap.parse_args()
    if a.what == "put":
        return put(a.paths)
    from huggingface_hub import HfApi, hf_hub_download

    if a.what == "list":
        start = tuple(FOLDER + p for p in a.paths) or (FOLDER,)
        print("\n".join(f[len(FOLDER) :] for f in HfApi().list_repo_files(REPO, repo_type="dataset") if f.startswith(start)))  # fmt: skip
        return 0
    for p in map(inside, a.paths):
        data = Path(hf_hub_download(REPO, FOLDER + p, repo_type="dataset")).read_bytes()  # fmt: skip
        (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / p).write_bytes(data)
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
