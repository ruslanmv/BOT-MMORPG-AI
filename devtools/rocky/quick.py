"""Off a rock sooner: go on as soon as she stands, instead of always waiting a second, and leave it first the way she came. Makes the change to outdoor_map/drive_explore.py:

python devtools/rocky/quick.py quick|back-first|both > quick.patch      # git apply quick.patch
"""

from __future__ import annotations

import difflib
import sys
import types
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "outdoor_map" / "drive_explore.py"
SETTLE = '''def settled(stream, sleep, clock, walking, longest: float):
    """The picture as soon as she stands again: two looks in a row with the walking screen, never later than ``longest`` seconds.
    A walking screen for one look only can be a flicker in the middle of the fall."""
    start, good = clock(), 0
    while True:
        sleep(0.1)
        full = stream.latest()
        good = good + 1 if walking(full) >= 0.55 else 0
        if good >= 2 or clock() - start >= longest:
            return full


'''
CHANGES = (
    ("def run(a, cal, send, stream", SETTLE + "def run(a, cal, send, stream"),
    ("                    sleep(1.0)\n                    full = stream.latest()\n", "                    full = settled(stream, sleep, clock, hud.score, 1.0)\n"),
    ("                    sleep(0.3)\n                    full = stream.latest()\n", "                    full = settled(stream, sleep, clock, hud.score, 0.3)\n"),
)  # fmt: skip
# the way she came is free of rocks for sure; until now it was only the fourth try
BACK = (
    ("                    # the last try: turn round and walk the way we came\n                    out = ex.escape_way(c2, tried) if n < 3 else (tried[0] + 180) % 360\n",
     "                    # first and last: back the way she came, that ground is free; between them towards the nearest road\n                    out = ex.escape_way(c2, tried) if n in (1, 2) else (tried[0] + 180) % 360\n"),
)  # fmt: skip
SETS = {"quick": CHANGES, "back-first": BACK, "both": CHANGES + BACK}


def changed(text: str, which: str = "both") -> str:
    for old, new in SETS[which]:
        if text.count(old) != 1:
            raise SystemExit(f"drive_explore.py is another version: {old[:60]!r} is there {text.count(old)} times")  # fmt: skip
        text = text.replace(old, new)
    return text


def module(which: str):
    """drive_explore with the change, for the bench; the file itself stays as it is."""
    m = types.ModuleType("drive_explore_quick")
    m.__file__ = str(FILE)
    exec(compile(changed(FILE.read_text(), which), str(FILE), "exec"), m.__dict__)
    return m


if __name__ == "__main__":
    old, which = FILE.read_text(), sys.argv[1] if len(sys.argv) > 1 else "both"
    name = "devtools/outdoor_map/drive_explore.py"
    sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), changed(old, which).splitlines(True), "a/" + name, "b/" + name))  # fmt: skip
