"""Verify the second challenge through the same authenticated Play routes."""

from pathlib import Path

from devtools.foobillard.app_check import verify_play as check


def verify_play(data_root: Path) -> dict:
    return check(data_root, policy_id="factory-foobillard_multi")
