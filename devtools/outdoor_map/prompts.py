"""May the explorer press F on this icon? The check that must pass before it does (AUTOLOOT.md). Pictures stay on this PC.

    python devtools/outdoor_map/prompts.py check --kinds <prompt_kinds folder> --other <folder> [--chest <folder>] [--item <folder>]

Saved panel rows that were NOT used to make the finder: ``--chest`` chests, ``--item`` things lying on the ground, ``--other``
everything that must never be pressed (talk, read, activate, waypoint, shop, domain). A person sorted them. Rule, written before any
check, for chests and items apart: at least 20 from different places and 30 others; 95% recognised as what they are; not one other row
taken for something to press. The result belongs to exactly these icons and this version of the finder.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect  # noqa: E402


def fingerprint(kinds: dict) -> str:
    h = hashlib.sha256(inspect.getsource(detect.prompt_kind).encode())
    for name in sorted(kinds):
        h.update(name.encode() + kinds[name].tobytes())
    return h.hexdigest()[:16]


def check(kinds: dict, other, chest=None, item=None) -> dict:
    def read(folder):
        return [
            im
            for im in (cv2.imread(str(f)) for f in sorted(Path(folder).glob("*.png")))
            if im is not None
        ]

    return check_images(
        kinds, read(other), read(chest) if chest else (), read(item) if item else ()
    )


def check_images(kinds, other, chest=(), item=()):
    """Apply the same rules to already sorted images, including a private review in place."""
    o = [take(detect.prompt_kind(im, kinds)) for im in other]
    out = {
        "icons": fingerprint(kinds),
        "others": len(o),
        "others_pressed": sum(map(bool, o)),
    }
    for kind, images in (("chest", chest), ("item", item)):
        got = [take(detect.prompt_kind(im, kinds)) for im in images]
        right = got.count(kind)
        good = (
            len(got) >= 20 and len(o) >= 30 and right >= 0.95 * len(got) and not any(o)
        )
        out[kind] = {"rows": len(got), "right": right, "pass": good}
    return out


def take(kind) -> str:
    """``chest``, ``item`` or nothing: everything else is never pressed."""
    if not kind or kind.startswith("never_"):
        return ""
    return "chest" if kind.startswith("chest") else "item" if kind == "item" else ""


def checked(folder, kinds: dict) -> set:
    """What has passed its check with exactly these icons."""
    try:
        d = json.loads((Path(folder) / "checked.json").read_text())
        return {
            k
            for k in ("chest", "item")
            if d["icons"] == fingerprint(kinds) and d[k]["pass"] is True
        }
    except (OSError, ValueError, KeyError, TypeError):
        return set()


class Finds:
    """Chests and things on the ground the explorer met, on the map they belong to. Only the kind: which item it is, nobody has told yet."""

    def __init__(self, file):
        self.file, self.all = Path(file), []
        if self.file.exists():
            self.all = [
                json.loads(x)
                for x in self.file.read_text(encoding="utf-8").splitlines()
            ]

    def note(
        self, kind: str, pos, pressed=False, near=10.0, row=None, rows=None
    ) -> None:
        """``row``: the panel picture, kept once per spot in the folder ``rows`` so that the name can be read later."""
        old = next(
            (
                f
                for f in self.all
                if f["kind"] == kind and math.dist(f["pos"], pos) < near
            ),
            None,
        )
        if old is None:
            old = {
                "kind": kind,
                "pos": [round(float(v), 1) for v in pos],
                "seen": time.time(),
                "pressed": None,
            }
            if row is not None and rows is not None:
                name = f"find_{len(self.all) + 1:04d}.png"
                Path(rows).mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(Path(rows) / name), row)
                old["row"] = (
                    f"{Path(rows).parent.name}/{Path(rows).name}/{name}"  # run folder / prompts / file
                )
            self.all.append(old)
        elif not pressed:
            return
        old["pressed"] = time.time() if pressed else old["pressed"]
        self.file.parent.mkdir(parents=True, exist_ok=True)
        part = self.file.with_name(self.file.name + ".part")
        part.write_text(
            "".join(json.dumps(f) + "\n" for f in self.all), encoding="utf-8"
        )
        part.replace(self.file)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    for n in ("--kinds", "--other"):
        c.add_argument(n, required=True)
    for n in ("--chest", "--item"):
        c.add_argument(n)
    a = ap.parse_args(argv)
    s = check(detect.load_kinds(a.kinds), a.other, a.chest, a.item)
    (Path(a.kinds) / "checked.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s))
    return 0 if s["chest"]["pass"] or s["item"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
