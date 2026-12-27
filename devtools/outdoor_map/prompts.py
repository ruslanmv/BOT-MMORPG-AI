"""May the explorer press F on this icon? The check that must pass before it does (AUTOLOOT.md). Pictures stay on this PC.

    python devtools/outdoor_map/prompts.py check --kinds <prompt_kinds folder> --chest <folder> --other <folder>

``--chest``: saved panel rows of chests that were NOT used to cut the icon out. ``--other``: rows of everything else (talk, read,
activate, waypoint, items, shop). A person sorted both. Rule, written before any check: at least 20 chests from different places and
30 others; 95% of the chests recognised; not one other row taken for a chest. The result belongs to exactly these icons.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect  # noqa: E402


def fingerprint(kinds: dict) -> str:
    h = hashlib.sha256()
    for name in sorted(kinds):
        h.update(name.encode() + kinds[name].tobytes())
    return h.hexdigest()[:16]


def check(kinds: dict, chest, other) -> dict:
    def read(folder):
        return [
            im
            for im in (cv2.imread(str(f)) for f in sorted(Path(folder).glob("*.png")))
            if im is not None
        ]

    c, o = read(chest), read(other)
    right = sum(may_take(detect.prompt_kind(im, kinds)) for im in c)
    wrong = sum(may_take(detect.prompt_kind(im, kinds)) for im in o)
    good = len(c) >= 20 and len(o) >= 30 and right >= 0.95 * len(c) and wrong == 0
    return {
        "chests": len(c),
        "right": right,
        "others": len(o),
        "wrong": wrong,
        "icons": fingerprint(kinds),
        "pass": good,
    }


def may_take(kind) -> bool:
    """Chests only. Items get their own check later; everything else is never pressed."""
    return bool(kind) and kind.startswith("chest")


def checked(folder, kinds: dict) -> bool:
    try:
        d = json.loads((Path(folder) / "checked.json").read_text())
        return d["pass"] is True and d["icons"] == fingerprint(kinds)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    for n in ("--kinds", "--chest", "--other"):
        c.add_argument(n, required=True)
    a = ap.parse_args(argv)
    s = check(detect.load_kinds(a.kinds), a.chest, a.other)
    (Path(a.kinds) / "checked.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s))
    return 0 if s["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
