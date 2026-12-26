"""Our Beyond All Reason bot: a BARb profile 'botmmo' = BARb's own 'dev' profile + our overrides (docs/bar-task.md).

BARb (CircuitAI build shipped with BAR) reads its behaviour from AI/Skirmish/BARb/stable/{config,script}/<profile>/.
This tool copies the 'dev' profile to '<name>' in the BAR install and applies OUR settings from an overrides file
(devtools/bar/profiles/<name>.json: {"economy.json": {"path.to.key": value, ...}, ...}), so the repository keeps only
our changes, never BARb's files. BARb's JSON files contain // comments; they are stripped before parsing and the
result is written as plain JSON (BARb reads both).

    python devtools/bar/botmmo_profile.py install --name botmmo --overrides devtools/bar/profiles/botmmo.json
    python devtools/bar/botmmo_profile.py hashes --name botmmo        # sha256 of every profile file (the freeze)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

DATA = Path("E:/Beyond-All-Reason/data")


def barb_dir(data: Path) -> Path:
    hits = sorted((data / "engine").glob("*/AI/Skirmish/BARb/stable"))
    if not hits:
        raise SystemExit("BARb not found in the BAR install")
    return hits[-1]


def strip_comments(text: str) -> str:
    """Remove // and /* */ comments outside strings (BARb's config style)."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))  # trailing commas


def set_path(doc: dict, dotted: str, value) -> None:
    keys = dotted.split(".")
    cur = doc
    for k in keys[:-1]:
        if k not in cur:
            raise KeyError(f"{dotted}: '{k}' not found")
        cur = cur[k]
    if keys[-1] not in cur:
        raise KeyError(
            f"{dotted}: '{keys[-1]}' not found (overrides change existing settings only)"
        )
    cur[keys[-1]] = value


def install(data: Path, name: str, overrides: dict, base: str = "dev") -> dict:
    root = barb_dir(data)
    for part in ("config", "script"):
        src, dst = root / part / base, root / part / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    changed = {}
    for fname, edits in overrides.items():
        f = root / "config" / name / fname
        doc = json.loads(strip_comments(f.read_text(encoding="utf-8")))
        for dotted, value in edits.items():
            set_path(doc, dotted, value)
        f.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        changed[fname] = sorted(edits)
    return {"profile": name, "base": base, "folder": str(root), "changed": changed}


def hashes(data: Path, name: str) -> dict:
    root = barb_dir(data)
    out = {}
    for part in ("config", "script"):
        for f in sorted((root / part / name).rglob("*")):
            if f.is_file():
                out[f"{part}/{name}/{f.relative_to(root / part / name).as_posix()}"] = (
                    hashlib.sha256(f.read_bytes()).hexdigest()
                )
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("--name", default="botmmo")
    i.add_argument("--overrides", default="")
    i.add_argument("--base", default="dev")
    h = sub.add_parser("hashes")
    h.add_argument("--name", default="botmmo")
    for s in (i, h):
        s.add_argument("--data", default=str(DATA))
    a = ap.parse_args(argv)
    data = Path(a.data)
    if a.cmd == "install":
        ov = (
            json.loads(Path(a.overrides).read_text(encoding="utf-8"))
            if a.overrides
            else {}
        )
        print(json.dumps(install(data, a.name, ov, a.base), indent=1))
    else:
        print(json.dumps(hashes(data, a.name), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
