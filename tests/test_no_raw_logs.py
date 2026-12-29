"""Raw logs live on Hugging Face, not in git (docs/LOGS.md; owner, 2026-12-29)."""

import hashlib
import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOGS = (".jsonl", ".log", ".npz", ".pt", ".csv")
LIMIT = 20_000
OLD = {
    "docs/connectx-results/final-negamax.jsonl",
    "docs/connectx-results/final-random.jsonl",
    "docs/mindustry-results/final-v11.jsonl",
    "docs/hungry-geese-results/final-greedy.jsonl",
    "docs/hungry-geese-results/final-random.jsonl",
    "docs/naev-results/choose.jsonl",
    "docs/naev-results/final.jsonl",
}


def test_no_new_raw_logs_in_git():
    r = subprocess.run(
        ["git", "ls-files", "-z", "docs", "devtools"], cwd=ROOT, capture_output=True
    )
    if r.returncode:
        pytest.skip("not a git checkout")
    names = [n for n in r.stdout.decode("utf-8").split("\0") if n.endswith(LOGS)]
    big = {
        n for n in names if (ROOT / n).is_file() and (ROOT / n).stat().st_size > LIMIT
    }
    assert big - OLD == set(), "put raw logs on Hugging Face: docs/LOGS.md"


def test_a_file_counts_as_safe_only_when_its_content_is_the_same():
    spec = importlib.util.spec_from_file_location(
        "logs_store", ROOT / "devtools/logs/store.py"
    )
    store = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store)
    data = b"hello\n"
    small = SimpleNamespace(
        lfs=None, blob_id="ce013625030ba8dba906f756967f9e9ca394464a"
    )
    big = SimpleNamespace(lfs=SimpleNamespace(sha256=hashlib.sha256(data).hexdigest()))
    assert store.same(small, data) and store.same(big, data)
    assert not store.same(small, b"other") and not store.same(big, b"other")
    with pytest.raises(ValueError):
        store.inside("../outside.txt")
