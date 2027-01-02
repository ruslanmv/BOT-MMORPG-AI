"""The production title, never the shorter model ID, decides reservation."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from devtools.game_factory.eligibility import inspect


def test_preflight_has_no_side_effects(tmp_path):
    factory = Path(__file__).resolve().parents[1] / "factory"
    run = subprocess.run(
        [sys.executable, "-B", factory, "eligibility", "X-Moto"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert run.returncode == 1, run.stderr
    result = json.loads(run.stdout)
    assert result["game_id"] == "x-moto" and result["held_out"]
    assert not result["can_build"]
    assert not list(tmp_path.iterdir())


def test_title_checks_do_not_grant_publication():
    assert not inspect("openra")["can_build"]
    assert not inspect(" x-MoTo ")["can_build"]
    for title in ("Blobby Volley 2", "CaveExpress"):
        info = inspect(title)
        assert info["can_build"] and not info["release_approved"]
    for title in ("xmoto", "x_moto", "unknown", "blobby_volley_v2"):
        with pytest.raises(ValueError, match="exact"):
            inspect(title)
