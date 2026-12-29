"""The shared research log on physics in our game AIs (docs/physics). No packages needed.

python devtools/physics/log.py new --session pc --game genshin --title "Falls from the small map"
python devtools/physics/log.py check     every entry complete?
python devtools/physics/log.py build     make docs/physics/LOG.md again from the entries
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[2] / "docs" / "physics"
FIELDS = ("title", "date", "session", "game", "outcome", "evidence", "branch", "files", "rule_first")
OUTCOMES = ("helped", "did not help", "unclear", "open")
EVIDENCE = ("calculated", "made-up world", "practice", "final test", "real game, offline", "real game, live")
PARTS = ("Question", "What we did", "Result", "Limits", "What it means for the next one")


def read(p: Path) -> tuple[dict, str]:
    m = re.match(r"---\n(.*?)\n---\n(.*)", p.read_text(encoding="utf-8"), re.DOTALL)
    if not m:
        raise ValueError(f"{p.name}: no header between --- lines")
    return dict(line.split(": ", 1) for line in m[1].splitlines() if ": " in line), m[2]


def problems(folder: Path) -> list:
    bad = []
    names = {p.name for p in folder.glob("*.md")}
    for p in sorted(folder.glob("*.md")):
        try:
            head, text = read(p)
        except ValueError as e:
            bad.append(str(e))
            continue
        bad += [f"{p.name}: {f} is missing" for f in FIELDS if not head.get(f, "").strip() or head[f].startswith("TODO")]
        if head.get("outcome") not in OUTCOMES:
            bad.append(f"{p.name}: outcome must be one of {OUTCOMES}")
        if head.get("evidence") not in EVIDENCE:
            bad.append(f"{p.name}: evidence must be one of {EVIDENCE}")
        if not p.name.startswith(head.get("date", "?") + "-"):
            bad.append(f"{p.name}: the file name must start with the date")
        if head.get("corrects") and head["corrects"] not in names:
            bad.append(f"{p.name}: corrects a file that does not exist")
        for part in PARTS:
            m = re.search(rf"^## {re.escape(part)}\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
            if not m or not m[1].strip() or "TODO" in m[1]:
                bad.append(f"{p.name}: '{part}' is empty")
    for game, numbers in json.loads((folder.parent / "constants.json").read_text(encoding="utf-8"))["games"].items():
        bad += [
            f"constants.json: {game}/{n} needs value, unit, how and source"
            for n, v in numbers.items()
            if not all(v.get(k) not in (None, "") for k in ("value", "unit", "how", "source"))
        ]
    return bad


def build(home: Path) -> str:
    rows = sorted(((read(p)[0], p.name) for p in (home / "log").glob("*.md")), key=lambda r: (r[0]["date"], r[1]), reverse=True)
    corrected = {h["corrects"] for h, _ in rows if h.get("corrects")}
    out = [
        "# Physics research log",
        "",
        "Made by `python devtools/physics/log.py build` from the files in `log/`. Do not edit by hand. Newest first.",
        "",
    ]
    out += ["Results so far: " + ", ".join(f"{sum(h['outcome'] == o for h, _ in rows)} {o}" for o in OUTCOMES) + ".", ""]
    out += ["| Date | Result | Outcome | Evidence | Game | Session |", "|---|---|---|---|---|---|"]
    for h, name in rows:
        note = " (corrected later)" if name in corrected else ""
        out.append(f"| {h['date']} | [{h['title']}](log/{name}){note} | **{h['outcome']}** | {h['evidence']} | {h['game']} | {h['session']} |")
    return "\n".join(out) + "\n"


def new(a) -> Path:
    day = dt.datetime.now(dt.timezone.utc).date().isoformat()
    slug = re.sub(r"[^a-z0-9]+", "-", a.title.lower()).strip("-")[:60]
    p = HOME / "log" / f"{day}-{a.session}-{slug}.md"
    if p.exists():
        raise SystemExit(f"{p.name} exists: old entries are not overwritten")
    head = {"title": a.title, "date": day, "session": a.session, "game": a.game, "outcome": "TODO " + " / ".join(OUTCOMES),
            "evidence": "TODO " + " / ".join(EVIDENCE), "branch": "TODO", "files": "TODO", "rule_first": "TODO yes / no"}  # fmt: skip
    p.write_text(
        "---\n" + "".join(f"{k}: {v}\n" for k, v in head.items()) + "---\n\n" + "\n".join(f"## {x}\nTODO\n" for x in PARTS), encoding="utf-8"
    )
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    n = sub.add_parser("new")
    for k in ("session", "game", "title"):
        n.add_argument("--" + k, required=True)
    sub.add_parser("check")
    sub.add_parser("build")
    a = ap.parse_args()
    if a.what == "new":
        print(new(a))
        return 0
    bad = problems(HOME / "log")
    print("\n".join(bad) or "all entries complete")
    if a.what == "build" and not bad:
        (HOME / "LOG.md").write_text(build(HOME), encoding="utf-8")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
