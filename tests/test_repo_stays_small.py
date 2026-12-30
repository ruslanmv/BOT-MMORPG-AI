"""Owner, 2026-12-29: no models or logs in the repository, they go to Hugging Face (docs/archive.md)."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODELS = re.compile(r"\.(pt|pth|ckpt|onnx|safetensors|h5|tflite|gguf)$")
LOGS = re.compile(r"\.(log|jsonl)(\.gz)?$")
LIMIT = 50_000  # bytes: small final scores that the website reads may stay


def test_no_models_and_no_long_logs():
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    files = [f for f in out.decode("utf-8").split("\0") if f]
    models = [f for f in files if MODELS.search(f)]
    logs = [
        f
        for f in files
        if LOGS.search(f) and (ROOT / f).is_file() and (ROOT / f).stat().st_size > LIMIT
    ]
    assert not models, f"models belong on Hugging Face: {models}"
    assert not logs, f"long logs belong on Hugging Face: {logs}"
