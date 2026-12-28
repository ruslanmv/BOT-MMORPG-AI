"""The change that passed climb-test-2, as a patch for outdoor_map: she listens to the way eyes at every look and remembers what they said. Without approved eyes nothing changes.

python devtools/rocky/climb_patch.py > climb.patch      # git apply climb.patch
"""

from __future__ import annotations

import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climb_land  # noqa: E402

# "back" was tested with eyes only; without them it is worse than today (2.66 recoveries a run against 2.00), so it waits for approved eyes
GATED = (
    "out = ex.escape_way(c2, tried) if n in (1, 2) else (tried[0] + 180) % 360",
    "out = ex.escape_way(c2, tried) if n in (1, 2) or (n == 0 and not trust_eyes) else (tried[0] + 180) % 360",
)
WEIGHT = (
    "DOUBT = 1.0  #",
    "DOUBT = 10.0  # more than turning back costs (rocky/README.md, 2026-12-28);",
)


def changed(text: str) -> str:
    for part in ("heed", "mind", "back"):
        for old, new in climb_land.CHANGES[part]:
            if text.count(old) != 1:
                raise SystemExit(
                    f"drive_explore.py is another version: {old[:70]!r} is there {text.count(old)} times"
                )
            text = text.replace(old, new)
    assert text.count(GATED[0]) == 1
    return text.replace(*GATED)


def files() -> dict:
    here = climb_land.FILE.parent
    a, b = here / "drive_explore.py", here / "explore_live.py"
    was, live = a.read_text(encoding="utf-8"), b.read_text(encoding="utf-8")
    assert live.count(WEIGHT[0]) == 1
    return {a: (was, changed(was)), b: (live, live.replace(*WEIGHT))}


if __name__ == "__main__":
    for path, (old, new) in files().items():
        name = f"devtools/outdoor_map/{path.name}"
        sys.stdout.writelines(
            difflib.unified_diff(
                old.splitlines(True), new.splitlines(True), "a/" + name, "b/" + name
            )
        )
