"""Teeworlds duel: the scripted opponent is frozen, and no script presses keys for the network."""

import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "devtools" / "teeworlds"
FROZEN = "435a1faf939c3e133e2bc29dcb96a767977488198955605e2e2b03f4bdd9081d"


def test_the_opponent_stays_as_it_was_frozen():
    text = (HERE / "arena.cpp").read_text(encoding="utf-8")
    part = text[
        text.index("    // ---- the scripted fighter") : text.index('extern "C" {')
    ]
    assert hashlib.sha256(part.encode()).hexdigest() == FROZEN


def test_final_maps_are_not_named_in_the_code():
    for file in HERE.glob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert not [m for m in ("lms1", "dm9", "ctf5", "ctf4") if m in text], file
