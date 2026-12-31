"""Private previews in My models. Only app-owned code and a reviewed, exact pair of files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .play import PlayManager, PlayPolicy

FOLDER = "factory-previews"
# Add a student and report digest here only after its frozen gameplay test passes.
PINS: Dict[str, Tuple[str, str]] = {
    "foobillard": (
        "87fff7cf4e10c39e6a48ee2f162162919c02a3747a79bd8e9487a9eef44d733b",
        "871d16f2fdc0501ba07f6480479deb73f7012bc02a0e480a6b65e5c768dd7aa5",
    )
}


def _read(path: Path, expected: str) -> dict:
    limit = 1024 * 1024
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing practice files")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Practice files changed")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Invalid practice file")
    return value


def checked_model(directory: Path, game: str) -> dict:
    if (
        game not in PINS
        or directory.is_symlink()
        or directory.parent.is_symlink()
        or {p.name for p in directory.iterdir()} != {"student.json", "report.json"}
    ):
        raise ValueError("Unverified practice model")
    weights, evidence = PINS[game]
    report = _read(directory / "report.json", evidence)
    if (
        report.get("schema") != "factory-score.v1"
        or report.get("game") != game
        or report.get("verdict") != "PASS"
        or report.get("weights_sha256") != weights
    ):
        raise ValueError("This practice model did not pass")
    return _read(directory / "student.json", weights)


def _foobillard(folder: Path) -> PlayPolicy:
    from .games import foobillard

    def make(_adapter):
        # A long-lived sidecar must not trust the earlier package scan.
        if not foobillard.ready():
            raise ValueError("The offline FooBillard++ engine is unavailable")
        return foobillard.make_policy(checked_model(folder, "foobillard"))

    make(None)  # Reject incompatible weights before offering Play.
    return PlayPolicy(
        policy_id="factory-foobillard",
        game_id="foobillard",
        title="FooBillard++ · Sink the 9",
        source="policy",
        evidence=str(folder / "report.json"),
        adapter_factory=foobillard.FoobillardAdapter,
        policy_factory=make,
        max_steps=foobillard.MAX_STEPS,
        notes="The AI picks a pocket. Watch the shot from above.",
    )


def register(manager: PlayManager, root: Path) -> List[Dict[str, Any]]:
    """Local only. Never accept a path, executable, adapter or policy ID from a bundle."""
    rows = []
    for game, build in (("foobillard", _foobillard),):
        folder = Path(root) / FOLDER / game
        if game not in PINS or not folder.is_dir():
            continue
        try:
            policy = build(folder)
        except (ValueError, ImportError, OSError):
            continue
        manager.register(policy)
        rows.append(
            {
                "origin": "factory",
                "game_id": game,
                "policy_id": policy.policy_id,
                "title": policy.title,
                "notes": policy.notes,
                "playable": True,
            }
        )
    return rows
