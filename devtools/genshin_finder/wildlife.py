"""Make wildlife.json: Genshin Impact's animals and how they are collected, from the free genshin-db (MIT licence, by theBowja).

    python -I devtools/genshin_finder/wildlife.py --folder <folder with english-animals.gz from build.py>

Facts only: name, kind (Beasts, Birds, Fish, Other) and how it counts in the game's archive:
capture = caught (crystalflies, lizards, frogs, crabs, butterflies by hand with F; birds and beasts drop their meat when beaten),
fish = only with a fishing rod, none = not collected. Plus NEVER_PRESS: words on an F panel that open a menu, a talk or a
domain instead of picking something up (seen on the PC's own panels, 2026-12-28, the owner confirmed the labels).
We did not check every animal in the game; a name not in this file is "unknown", and unknown means: do not press F.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

HOW = {
    "COUNT_TYPE_CAPTURE": "capture",
    "COUNT_TYPE_FISH": "fish",
    "COUNT_TYPE_NONE": "none",
}
# F panels on the PC that are not things to pick up (the owner's labels, 2026-12-28): a menu, a talk or a place
NEVER_PRESS = [
    "Cook",
    "Investigate",
    "Statue of The Seven",
    "Temple of the Falcon",
    "Talk",
    "Read",
    "Open",
    "Domain",
    "Shop",
]
COMMIT = "005ae9d5174620f2dc82da2aeed4a5d3fce64ef1"  # the same genshin-db version as build.py


def make(folder: Path) -> dict:
    d = json.load(gzip.open(folder / "english-animals.gz"))["data"]["English"]
    rows = d.get("animals", d)
    animals = sorted(
        (
            {
                "name": v["name"],
                "kind": v.get("categoryText") or v.get("category", ""),
                "how": HOW.get(v.get("countType"), "unknown"),
            }  # fmt: skip
            for v in rows.values()
            if isinstance(v, dict) and v.get("name")
        ),
        key=lambda a: a["name"],
    )
    return {
        "source": f"genshin-db by theBowja, MIT, commit {COMMIT}",
        "checked_in_the_game": False,
        "never_press": NEVER_PRESS,
        "animals": animals,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--folder", required=True, type=Path)
    ap.add_argument(
        "--out", type=Path, default=Path(__file__).with_name("wildlife.json")
    )
    a = ap.parse_args(argv)
    out = make(a.folder)
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {"animals": len(out["animals"]), "never_press": len(out["never_press"])}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
