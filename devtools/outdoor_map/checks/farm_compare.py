"""Practice check of farming: she has explored a made-up land; does a round collect more than going on exploring? No game.

    python devtools/outdoor_map/checks/farm_compare.py 481-484 [seconds of collecting] [enemies]

First 4 minutes of exploring, with everything seen and nothing taken. Then the same land, map and starting point twice: once
exploration, once farming. Without "enemies" there are none. A quarter of the things are gone in the meantime, and nobody tells her.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import modes_compare as mc  # noqa: E402


def compare(seed, seconds=150.0, before=240.0, enemies=False) -> dict:
    w = mc.World(seed)
    foes = w.foes if enemies else []
    w.foes, r = [], np.random.default_rng(seed + 7)
    # a rich land, like the one the planner was tested on: 60 things, most of them off the path
    w.things = [w.line[i] + r.uniform(-18, 18, 2) for i in r.integers(4, len(w.line) - 4, 60)]  # fmt: skip
    with tempfile.TemporaryDirectory() as t:
        first = Path(t) / "first"
        first.mkdir()
        mc.run(seed, "exploration", before, w, first / "land", ())
        seen = [json.loads(x) for x in (first / "land.finds.jsonl").read_text().splitlines()] if (first / "land.finds.jsonl").exists() else []  # fmt: skip
        r = np.random.default_rng(seed)
        w.things = [q for q in w.things if r.random() > 0.25]
        out = {"world": seed, "seen": len(seen)}
        for mode in ("exploration", "farming"):
            again = Path(t) / mode
            shutil.copytree(first, again)
            v = copy.deepcopy(w)
            v.foes = copy.deepcopy(foes)  # they come after the exploring
            had = len(v.opened)
            s = mc.run(seed, mode, seconds, v, again / "land")
            out[mode] = {"lowest_health": round(v.lowest, 2), "bad_fights": int(v.bad), "beaten": v.beaten, "things": v.picked + len(v.opened) - had, "new": s["new"], "stopped": s["stopped"][:60], **({"farming": s["farming"]} if "farming" in s else {})}  # fmt: skip
    return out


if __name__ == "__main__":
    lo, hi = (int(v) for v in sys.argv[1].split("-"))
    for seed in range(lo, hi + 1):
        print(json.dumps(compare(seed, *map(float, sys.argv[2:3]), enemies="enemies" in sys.argv)), flush=True)
