"""The MMORPG self-test (record, train, check, play on a pretend game) that the installer's CI job runs with the
installed app's own Python, and the CI wiring that builds, installs and starts the real exe."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "build-windows-installer.yml"
SMOKE = ROOT / "scripts" / "installed_app_smoke.ps1"


def test_the_mmorpg_chain_learns_and_plays_a_pretend_game(tmp_path):
    pytest.importorskip("torch")
    from bot_mmorpg.plugins.gameplay import selftest

    report = selftest.run(tmp_path, minutes=1.0)
    assert report["ok"], report
    assert report["steps"]["record"]["pictures"] == 600
    assert report["steps"]["play"]["keys_left_down"] == []
    assert not (tmp_path / "active_model.json").exists()  # never activated


def test_pretend_player_presses_what_the_scene_asks_for():
    from bot_mmorpg.plugins.gameplay.selftest import EVENTS, WALK, PretendGame

    g = PretendGame(3)
    seen = set()
    for _ in range(4000):
        g.tick()
        assert WALK[g.walk] <= g.keys()
        assert (EVENTS[g.event] in g.keys()) == (g.event != "none")
        seen.add((g.walk, g.event))
    assert len(seen) == len(WALK) * 3  # every walk with every event


def test_ci_builds_installs_and_starts_the_exe_from_ultimate():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "branches: [ master, develop, ultimate ]" in text
    assert "installed_app_smoke.ps1" in text
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "run: cargo test" in ci  # the desktop shell's own tests run on every pull request
    # only master publishes the nightly installer; ultimate keeps a build artifact
    nightly = text.split("- name: Upload installer EXE to Nightly Release", 1)[1]
    assert "if: github.ref == 'refs/heads/master'" in nightly[:200]


def test_installed_app_smoke_checks_what_a_player_needs():
    text = SMOKE.read_text(encoding="ascii")  # Windows PowerShell 5.1: ASCII only
    for needed in (
        "/health",
        "/premium/status",
        "/premium/play/teach/status",
        "bot_mmorpg.plugins.gameplay.selftest",
        "CloseMainWindow",
        "Uninstall.exe",
        "pynput.keyboard",
        "win32api",
    ):
        assert needed in text, needed
