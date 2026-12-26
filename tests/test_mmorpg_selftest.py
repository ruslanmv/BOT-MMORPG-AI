"""The MMORPG self-test (record, train, check, play on a pretend game) that the installer's CI job runs with the
installed app's own Python, and the CI wiring that builds, installs and starts the real exe."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "build-windows-installer.yml"
SMOKE = ROOT / "scripts" / "installed_app_smoke.ps1"


def test_the_whole_chain_runs_on_a_pretend_mmorpg(tmp_path):
    """Record -> train (in its own process) -> check -> play. One minute is too short to play well: how well it plays
    is measured by the installer job, with the installed app's own Python and four minutes of play."""
    pytest.importorskip("torch")
    from bot_mmorpg.plugins.gameplay import selftest

    report = selftest.run(tmp_path, minutes=1.0, worlds=1)
    steps = report["steps"]
    assert steps["record"]["pictures"] > 500
    assert 0 < steps["train"]["test"]["micro_f1"] <= 1 and steps["train"]["baseline"]
    if steps["train"]["accepted"]:
        assert steps["play"]["keys_left_down"] == []
    else:
        assert "guess without looking" in report["why"]
    assert not (tmp_path / "active_model.json").exists()  # never activated


def test_the_pretend_mmorpg_needs_eyes():
    """The self-test means something only if a player does far better than standing still or pressing at random."""
    import random

    from bot_mmorpg.plugins.gameplay import selftest

    def idle(img):
        return {"hold": set(), "tap": [], "move": (0, 0), "at": (0.5, 0.5)}

    dice = random.Random(1)

    def masher(img):
        return {
            "hold": {"W"},
            "tap": [k for k in ("LMB", "1", "E") if dice.random() < 0.3],
            "move": (dice.choice((-40, 0, 40)), 0),
            "at": (dice.random(), dice.random()),
        }

    you = selftest.person(7, minutes=2)
    assert (
        you["beaten"] >= 10 and you["opened"] >= 3 and you["on_path"] > 0.4
    )  # it stops to fight
    nothing, chance = selftest.play(idle, 7, 2), selftest.play(masher, 7, 2)
    assert nothing["beaten"] == nothing["opened"] == 0 and nothing["left_down"] == []
    # a wrong press costs a second, so pressing at random gets nowhere (the AI needs half of what the player reaches)
    assert chance["beaten"] <= 0.1 * you["beaten"] and chance["opened"] <= 0.1 * you["opened"], chance  # fmt: skip


def test_ci_builds_installs_and_starts_the_exe_from_ultimate():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "branches: [ master, develop, ultimate ]" in text
    assert "installed_app_smoke.ps1" in text
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert (
        "run: cargo test" in ci
    )  # the desktop shell's own tests run on every pull request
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
