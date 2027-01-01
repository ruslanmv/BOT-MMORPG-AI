"""Which SuperTux levels the AI may practise on, and which are kept back.

practice: the AI learns here.   check: used to compare versions.   final: driven once, at the end.
halloween: kept back too; the AI never sees them before the final.
The split is by a fingerprint of the file name, so nobody can pick the easy ones.
"""

import hashlib
import re
from functools import lru_cache

from .build import DATA

SKIP = ("intro", "outro", "credits")


@lru_cache(None)
def levels(part):
    found = []
    for file in sorted((DATA / "levels").glob("*/*.stl")):
        world, text = file.parent.name, file.read_text(errors="replace")
        if world in ("test", "misc") or file.stem in SKIP:
            continue
        # a level with its own finish line, and no boss as the only way out
        if 'endsequence' not in text or "sequencetrigger" not in text:
            continue
        rooms = len(re.findall(r"^\s*\(sector\b", text, re.M))
        name = f"{world}/{file.stem}"
        if world == "halloween2014":
            kind = "halloween"
        elif rooms > 1:
            continue  # doors between rooms: a later lesson
        else:
            n = int(hashlib.sha256(name.encode()).hexdigest(), 16) % 100
            kind = "practice" if n < 60 else "check" if n < 80 else "final"
        if kind == part:
            found.append(name)
    return tuple(found)


def path(name):
    if name.startswith("made/"):
        return f"{name}.stl"  # from our own level maker
    return f"levels/{name}.stl"  # inside the game's own data folder
