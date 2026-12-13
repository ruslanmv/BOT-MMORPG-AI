"""Press every button on the original launcher tabs; no page may throw.

Runs the browser script tests/ui/click_all_buttons.js when Node.js with
Playwright is available (developer machines, the cloud dev container). It is
skipped, with the reason shown, where they are not installed (e.g. CI). The
static check in test_original_ui_buttons.py always runs.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _node_playwright() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True, timeout=60
    )
    return r.returncode == 0


@pytest.mark.skipif(not _node_playwright(), reason="needs Node.js with Playwright")
def test_every_original_button_can_be_clicked_without_page_errors():
    r = subprocess.run(
        ["node", str(ROOT / "tests" / "ui" / "click_all_buttons.js"), str(ROOT)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    lines = [x for x in r.stdout.splitlines() if x.startswith("{")]
    assert lines, (
        f"no result from the browser script: {r.stdout[-500:]} {r.stderr[-500:]}"
    )
    out = json.loads(lines[-1])
    assert "fatal" not in out, out.get("fatal")
    clicked = out["clicked"]
    assert out["errors"] == [], f"page errors while clicking: {out['errors']}"
    for tab in ("dashboard", "wizard", "teach", "train", "models", "run"):
        assert clicked[tab] > 0, f"no buttons clicked on {tab}: {clicked}"
    assert clicked["settings_tabs"] >= 6
