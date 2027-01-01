"""Record or check selected files in a local Git commit. See docs/learning-lab/README.md."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "learning-lab-sources.v1"


def git(root, *args):
    return subprocess.run(
        ["git", "--literal-pathspecs", *args],
        cwd=root,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"},
        check=True,
        capture_output=True,
    ).stdout


def snapshot(root, paths, commit="HEAD"):
    """Read regular files from one committed tree, ignoring local changes."""
    if commit != "HEAD" and not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit):
        raise ValueError("use a full commit ID")
    if not paths or any(not isinstance(p, str) or not p for p in paths):
        raise ValueError("supply one or more files")
    if len(set(paths)) != len(paths):
        raise ValueError("duplicate paths")
    revision = git(root, "rev-parse", "--verify", commit + "^{commit}").decode().strip()
    records = git(root, "ls-tree", "-z", "--full-tree", revision, "--", *paths)
    files = {}
    for entry in records.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind == "blob" and mode in ("100644", "100755"):
            files[name.decode()] = oid
    if set(files) != set(paths):
        raise ValueError("use exact, repository-relative paths to committed regular files")
    return {"schema": SCHEMA, "commit": revision, "files": files}


def verify(root, record):
    if not isinstance(record, dict) or not isinstance(record.get("files"), dict):
        raise ValueError("invalid source snapshot")
    commit = record.get("commit")
    if not isinstance(commit, str) or commit == "HEAD":
        raise ValueError("missing pinned commit")
    if snapshot(root, list(record["files"]), commit) != record:
        raise ValueError("source snapshot mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", help="file paths from the repository root")
    parser.add_argument("--check", action="store_true", help="verify a snapshot on stdin")
    args = parser.parse_args()
    if args.check and args.paths:
        parser.error("--check reads only standard input")
    try:
        if args.check:
            verify(ROOT, json.load(sys.stdin))
            print("Source snapshot verified.")
        else:
            print(json.dumps(snapshot(ROOT, args.paths), indent=2, sort_keys=True))
    except (OSError, subprocess.CalledProcessError):
        parser.error("check file paths and make sure the commit is available locally")
    except (json.JSONDecodeError, UnicodeError):
        parser.error("expected UTF-8 paths and valid JSON")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
