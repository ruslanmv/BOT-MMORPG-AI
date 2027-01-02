"""Re-run the feasibility checks of the next-games registry (``games.json``) and print a matrix.

    python3 devtools/next_games/feasibility.py            # table
    python3 devtools/next_games/feasibility.py --json     # machine-readable
    python3 devtools/next_games/feasibility.py --offline  # registry only, no network

A check is either {"url": ..., "expect": 200} (HEAD request, redirects followed) or
{"path": ...} (exists on this machine). Results are what this machine sees now; the
registry's "verified" lines keep the dated history. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINEERING = {
    "PLANNED",
    "ADAPTER_READY",
    "TRAINING",
    "TRAINED",
    "EVALUATED",
    "PASSED",
    "FAILED",
    "BLOCKED",
}
MEDIA = {
    "MISSING",
    "REPLAY_READY",
    "CAPTURE_READY",
    "EVIDENCE_READY",
    "STUDIO_READY",
    "TUTORIAL_DRAFTED",
    "TUTORIAL_APPROVED",
}
PUBLICATION = {
    "LOCAL_ONLY",
    "RESEARCH_ONLY",
    "DEV_ELIGIBLE",
    "PUBLIC_ELIGIBLE",
    "AWAITING_APPROVAL",
    "APPROVED",
    "PUBLISHED",
}
RUNTIMES = ("linux_headless", "linux_gui", "windows_pc", "linux")
REQUIRED = (
    "id",
    "priority",
    "title",
    "experiment",
    "interface",
    "bots_allowed",
    "runtime",
    "status",
    "media",
    "publication",
    "verified",
    "next",
    "checks",
)


def load(path: Path = HERE / "games.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def problems(reg: dict) -> list[str]:
    """Registry consistency (tested): fields, status words, blockers explained."""
    out = []
    ids = set()
    for g in reg.get("games", []):
        gid = g.get("id", "?")
        for f in REQUIRED:
            if f not in g:
                out.append(f"{gid}: missing {f}")
        if gid in ids:
            out.append(f"{gid}: duplicate id")
        ids.add(gid)
        if g.get("status") not in ENGINEERING:
            out.append(f"{gid}: engineering status {g.get('status')!r}")
        if g.get("media") not in MEDIA:
            out.append(f"{gid}: media status {g.get('media')!r}")
        if g.get("publication") not in PUBLICATION:
            out.append(f"{gid}: publication status {g.get('publication')!r}")
        if g.get("status") == "BLOCKED" and not g.get("blocker"):
            out.append(f"{gid}: BLOCKED without a blocker")
        if not str(g.get("runtime", "")).startswith(RUNTIMES):
            out.append(f"{gid}: unknown runtime {g.get('runtime')!r}")
        if g.get("publication") == "PUBLISHED" and g.get("status") != "PASSED":
            out.append(f"{gid}: published without a passed test")
    return out


def run_check(check: dict, opener=None, timeout: float = 20.0) -> dict:
    if "path" in check:
        return {
            "name": check["name"],
            "ok": os.path.exists(check["path"]),
            "detail": check["path"],
        }
    req = urllib.request.Request(check["url"], method="HEAD")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            code = r.status
    except Exception as e:  # noqa: BLE001 -- report, don't fail
        code = getattr(e, "code", None) or type(e).__name__
    return {
        "name": check["name"],
        "ok": code == check.get("expect", 200),
        "detail": code,
    }


def matrix(reg: dict, offline: bool = False, opener=None) -> list[dict]:
    rows = []
    for g in reg["games"]:
        checks = [] if offline else [run_check(c, opener) for c in g.get("checks", [])]
        rows.append({
            "priority": g["priority"], "id": g["id"], "title": g["title"], "runtime": g["runtime"],
            "status": g["status"], "media": g["media"], "publication": g["publication"],
            "checks_ok": sum(c["ok"] for c in checks), "checks": checks, "blocker": g.get("blocker"),
            "next": g["next"],
        })  # fmt: skip
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--offline", action="store_true")
    o = ap.parse_args(argv)
    reg = load()
    bad = problems(reg)
    rows = matrix(reg, offline=o.offline)
    if o.json:
        print(json.dumps({"problems": bad, "games": rows}, indent=1))
    else:
        for r in rows:
            c = "" if o.offline else f" checks {r['checks_ok']}/{len(r['checks'])}"
            print(
                f"{str(r['priority']):>9}  {r['title']:<20} {r['status']:<8} {r['runtime']:<32}{c}  next: {r['next'][:70]}"
            )
        for p in bad:
            print("PROBLEM:", p)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
