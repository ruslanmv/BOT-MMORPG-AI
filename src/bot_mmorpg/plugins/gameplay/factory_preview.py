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
    "dust_racing": (
        "fc14c7e895c8a1aba6bea63af4225e7fe6f852ce2ad0620a51f05912a625a029",
        "b0cf756c069eecd45aae0908a788ff4e9da5f5c85428018c87b9ac7139c8f2e8",
    ),
    "foobillard_multi": (
        "f61c32cc241d5ef30d7583e4cdb04ed21ce482eb1db1a6d0dbb40017a1d24800",
        "666a3d0985dea8138aca6c7e5013de8920023a3f2505c0865ea96838dc9a3f26",
    ),
    "foobillard": (
        "87fff7cf4e10c39e6a48ee2f162162919c02a3747a79bd8e9487a9eef44d733b",
        "871d16f2fdc0501ba07f6480479deb73f7012bc02a0e480a6b65e5c768dd7aa5",
    ),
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


def _foobillard(folder: Path, challenge: str) -> PlayPolicy:
    if challenge == "foobillard_multi":
        from .games import foobillard_multi as player

        title = "FooBillard++ · Split the pack"
        notes = "The AI picks a ball, a pocket and how hard to hit."
    else:
        from .games import foobillard as player

        title = "FooBillard++ · Sink the 9"
        notes = "The AI picks a pocket. Watch the shot from above."

    def make(_adapter):
        # A long-lived sidecar must not trust the earlier package scan.
        if not player.ready():
            raise ValueError("The offline FooBillard++ engine is unavailable")
        return player.make_policy(checked_model(folder, challenge))

    make(None)  # Reject incompatible weights before offering Play.
    return PlayPolicy(
        policy_id=f"factory-{challenge}",
        game_id="foobillard",
        title=title,
        source="policy",
        evidence=str(folder / "report.json"),
        adapter_factory=player.FoobillardAdapter,
        policy_factory=make,
        max_steps=player.MAX_STEPS,
        notes=notes,
    )


def _dust_racing(folder: Path, challenge: str) -> PlayPolicy:
    from .games import dust_racing as player

    def make(_adapter):
        return player.make_policy(checked_model(folder, challenge))

    make(None)  # Verify files, engine and dependencies without launching a game.
    return PlayPolicy(
        policy_id=f"factory-{challenge}",
        game_id=challenge,
        title="Dust Racing 2D · Time trial",
        source="policy",
        evidence=str(folder / "report.json"),
        adapter_factory=player.DustAdapter,
        policy_factory=make,
        max_steps=player.MAX_STEPS,
        notes="Watch the AI steer, accelerate and brake for one practice lap.",
    )


def _blobby_volley(folder: Path, challenge: str) -> PlayPolicy:
    from .games import blobby_volley as player

    title = {
        "blobby_volley": "Practice match",
        "blobby_volley_v2": "Attack practice",
        "blobby_volley_v3": "Return practice",
    }[challenge]

    def make(_adapter):
        return player.make_policy(checked_model(folder, challenge), challenge=challenge)

    make(None)  # Check the model, engine and renderer before offering Play.
    return PlayPolicy(
        policy_id=f"factory-{challenge}",
        game_id=player.VolleyAdapter.game_id,
        title=f"Blobby Volley 2 · {title}",
        source="policy",
        evidence=str(folder / "report.json"),
        adapter_factory=lambda: player.VolleyAdapter(challenge=challenge),
        policy_factory=make,
        max_steps=player.MAX_STEPS,
        notes="Watch the AI move and jump. First to 3, win by 2.",
    )


def register(manager: PlayManager, root: Path) -> List[Dict[str, Any]]:
    """Local only. Never accept a path, executable, adapter or policy ID from a bundle."""
    rows = []
    previews = {
        "foobillard": _foobillard,
        "foobillard_multi": _foobillard,
        "dust_racing": _dust_racing,
        "blobby_volley": _blobby_volley,
        "blobby_volley_v2": _blobby_volley,
        "blobby_volley_v3": _blobby_volley,
    }
    for challenge, create_policy in previews.items():
        folder = Path(root) / FOLDER / challenge
        if challenge not in PINS or not folder.is_dir():
            continue
        try:
            policy = create_policy(folder, challenge)
        except (ValueError, ImportError, OSError):
            continue
        manager.register(policy)
        rows.append(
            {
                "origin": "factory",
                "game_id": policy.game_id,
                "policy_id": policy.policy_id,
                "title": policy.title,
                "notes": policy.notes,
                "playable": True,
            }
        )
    return rows
