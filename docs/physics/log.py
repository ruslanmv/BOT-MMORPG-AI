"""The research history of physics in our players: one small file per result, so sessions never overwrite each other.

    python docs/physics/log.py new --who core --topic ball-in-one-second     # makes the file, you fill it in
    python docs/physics/log.py check                                         # is every file complete?
    python docs/physics/log.py build                                         # writes HISTORY.md (Core AI does this)
"""

from __future__ import annotations

import argparse
import datetime
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
WHO = {"core": "Core AI", "pc": "PC training", "games": "Games Lab", "studio": "Video Studio", "chatgpt": "ChatGPT", "owner": "Owner"}  # fmt: skip
RESULTS = {"helped": "✅ helped", "no": "❌ did not help", "unclear": "❔ not clear", "found": "📐 found out", "open": "⏳ still running"}  # fmt: skip
EVIDENCE = ("calculated", "made-up world", "practice", "final test", "real game, offline", "real game, live")  # fmt: skip
FIELDS = ("who", "game", "question", "result", "evidence", "numbers", "rule first", "proof", "learned", "next")  # fmt: skip


def read(path: Path) -> dict:
    out = {"file": path.name, "date": path.name[:10]}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"- \*\*(.+?):\*\* ?(.*)", line)
        if m:
            out[m[1].lower()] = m[2].strip()
        elif line.startswith("# "):
            out["title"] = line[2:].strip()
    return out


def problems(e: dict) -> list[str]:
    bad = [f for f in ("title", *FIELDS) if not e.get(f) or e[f] == "..."]
    if e.get("who") not in WHO:
        bad.append(f"who must be one of {', '.join(WHO)}")
    if e.get("result") not in RESULTS:
        bad.append(f"result must be one of {', '.join(RESULTS)}")
    if e.get("evidence") not in EVIDENCE:
        bad.append(f"evidence must be one of {'; '.join(EVIDENCE)}")
    if not re.match(r"\d{4}-\d\d-\d\d-", e["file"]):
        bad.append("file name must start with the date")
    return bad


def entries(folder: Path = HERE / "entries") -> list[dict]:
    return [read(p) for p in sorted(folder.glob("*.md"))]


def table(rows: list[dict]) -> str:
    old = {e["corrects"] for e in rows if e.get("corrects")}
    cell = lambda s: s.replace("|", "\\|")  # noqa: E731
    head = "# History\n\nMade by `python docs/physics/log.py build` from the files in `entries/`. Do not edit by hand. Newest first.\n\n"
    head += "| Date | Who | Game | Question | Result | Evidence | Numbers |\n|---|---|---|---|---|---|---|\n"
    lines = [
        f"| {e['date']} | {WHO[e['who']]} | {cell(e['game'])} | [{cell(e['question'])}](entries/{e['file']}) | {RESULTS[e['result']]}{' (corrected later)' if e['file'] in old else ''} | {e['evidence']} | {cell(e['numbers'])} |"
        for e in reversed(rows)
    ]
    return head + "\n".join(lines) + "\n"


def new(who: str, topic: str, folder: Path = HERE / "entries") -> Path:
    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    path = folder / f"{day}-{who}-{re.sub(r'[^a-z0-9]+', '-', topic.lower()).strip('-')}.md"
    if path.exists():
        raise SystemExit(f"{path.name} is already there: results are added, never overwritten")
    body = "\n".join(f"- **{f.capitalize()}:** {who if f == 'who' else '...'}" for f in FIELDS)
    path.write_text(f"# {topic}\n\n{body}\n", encoding="utf-8")
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["new", "check", "build"])
    ap.add_argument("--who", choices=list(WHO))
    ap.add_argument("--topic")
    a = ap.parse_args()
    if a.what == "new":
        if not a.who or not a.topic:
            ap.error("new needs --who and --topic")
        print(new(a.who, a.topic))
        return 0
    bad = {e["file"]: problems(e) for e in entries()}
    for e in entries():
        if e.get("corrects") and e["corrects"] not in bad:
            bad[e["file"]].append("corrects a file that does not exist")
    bad = {k: v for k, v in bad.items() if v}
    for name, what in bad.items():
        print(f"{name}: {'; '.join(what)}")
    if a.what == "build" and not bad:
        (HERE / "HISTORY.md").write_text(table(entries()), encoding="utf-8")
    print(f"{len(entries())} results, {len(bad)} incomplete")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
