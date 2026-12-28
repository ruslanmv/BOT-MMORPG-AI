"""With and without the way eyes, in pairs: same start, same saved map, order fixed before the first run. Rule: WAY_EYES_PAIRS.md.

    python devtools/outdoor_map/checks/way_eyes_pairs.py next                 # what comes now: pair, place, with or without
    python devtools/outdoor_map/checks/way_eyes_pairs.py run -- <drive_explore options, without --out, --memory, --seconds, --way-eyes>
    python devtools/outdoor_map/checks/way_eyes_pairs.py result

The character has to stand at the place's statue, healed, before every ``run``. Everything stays in .dev-data/way_eyes_pairs on this PC.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLACES, PAIRS, SECONDS = ("A", "B", "C"), 6, 300
# decided by lot on 2026-12-28, before the first run: does the pair begin with the eyes?
EYES_FIRST = (True, False, False, True, True, False)
LONG_ENOUGH, REPEATS = 3.0, 2  # minutes; pairs that may be played again


def rows(folder: Path) -> list:
    f = folder / "runs.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def pairs(done: list) -> list:
    """[(place, first run, second run or None)] in the order played."""
    return [(done[i]["place"], done[i], done[i + 1] if i + 1 < len(done) else None) for i in range(0, len(done), 2)]  # fmt: skip


def good(p) -> bool:
    return p[2] is not None and min(p[1]["minutes"], p[2]["minutes"]) >= LONG_ENOUGH


def coming(done: list):
    """The next run, or None when all is played."""
    ps = pairs(done)
    if ps and ps[-1][2] is None:
        return {"pair": ps[-1][1]["pair"], "place": ps[-1][0], "eyes": not ps[-1][1]["eyes"], "second": True}  # fmt: skip
    ok = {p[1]["pair"] for p in ps if good(p)}
    left = [n for n in range(PAIRS) if n not in ok]
    fresh = [n for n in left if n not in {p[1]["pair"] for p in ps}]
    if not fresh and (not left or len(ps) - PAIRS >= REPEATS):
        return None
    n = (fresh or left)[0]
    return {"pair": n, "place": PLACES[n % len(PLACES)], "eyes": EYES_FIRST[n], "second": False}  # fmt: skip


def verdict(done: list) -> dict:
    use = [p for p in pairs(done) if good(p)]
    arm = {True: [], False: []}
    fewer = 0
    for _, a, b in use:
        w, o = (a, b) if a["eyes"] else (b, a)
        arm[True].append(w)
        arm[False].append(o)
        fewer += w["recoveries"] / w["minutes"] < o["recoveries"] / o["minutes"]
    out = {"pairs": len(use), "fewer_recoveries_with_eyes": fewer}
    for name, eyes in (("with", True), ("without", False)):
        m = sum(r["minutes"] for r in arm[eyes])
        out[name] = {"minutes": round(m, 1), "recoveries": sum(r["recoveries"] for r in arm[eyes]), "new": sum(r["new"] for r in arm[eyes])}  # fmt: skip
        out[name] |= {"recoveries_per_min": round(out[name]["recoveries"] / m, 2), "new_per_min": round(out[name]["new"] / m, 1)} if m else {}  # fmt: skip
        out[name]["ended_early"] = [r["stopped"] for r in done if r["eyes"] is eyes and r["minutes"] < LONG_ENOUGH]  # fmt: skip
    if len(use) == PAIRS:
        w, o = out["with"], out["without"]
        out["eyes_stay_on"] = fewer >= 5 and w["recoveries_per_min"] <= 0.75 * o["recoveries_per_min"] and w["new_per_min"] >= 0.9 * o["new_per_min"]  # fmt: skip
    return out


def play(folder: Path, weights: Path, memory: Path, options: list, start=subprocess.run) -> dict:  # fmt: skip
    now = coming(rows(folder))
    if now is None:
        raise SystemExit("all pairs are played: result")
    for bad in ("--out", "--memory", "--seconds", "--way-eyes", "--teleport"):
        if bad in options:
            raise SystemExit(f"{bad} is not for you to give")
    k = len(rows(folder)) + 1
    d = folder / f"run-{k:02d}"
    if d.exists():
        raise SystemExit(f"{d} is there without a result: look at it, then rename it")
    base = folder / f"map-before-pair-{(k + 1) // 2:02d}"
    if not now["second"]:  # both runs of a pair begin with this very map
        shutil.copytree(memory.parent, base)
    shutil.copytree(base, d / "memory")
    cmd = [sys.executable, str(HERE.parent / "drive_explore.py"), *options, "--seconds", str(SECONDS), "--out", str(d), "--memory", str(d / "memory" / memory.name)]  # fmt: skip
    cmd += ["--way-eyes", str(weights)] if now["eyes"] else []
    with (d / "log.txt").open("w") as log:
        start(cmd, cwd=REPO, stdout=log, stderr=subprocess.STDOUT)
    end = next((json.loads(x) for x in reversed((d / "log.txt").read_text(errors="replace").splitlines()) if x.startswith('{"stopped"')), None)  # fmt: skip
    if end is None:
        raise SystemExit(f"no summary: see {d / 'log.txt'}")
    if now["eyes"] and (end.get("way_eyes") or {}).get("only_watching") is not False:
        raise SystemExit("the eyes were not trusted in this run (passed.json missing here?): it does not count")  # fmt: skip
    row = now | {"run": k, "minutes": end["minutes"], "recoveries": end["recoveries"], "new": end["new_squares_this_run"], "stopped": end["stopped"], "way_eyes": end.get("way_eyes")}  # fmt: skip
    with (folder / "runs.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
    return row


def main() -> None:
    dev = REPO / ".dev-data"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["next", "run", "result"])
    ap.add_argument("--folder", type=Path, default=dev / "way_eyes_pairs")
    ap.add_argument("--weights", type=Path, default=dev / "outdoor_obstacles" / "way_eyes.pt")  # fmt: skip
    ap.add_argument("--map", type=Path, default=dev / "game_sessions" / "memory" / "main")  # fmt: skip
    ap.add_argument("options", nargs="*")
    a = ap.parse_args()
    if a.what == "run":
        print(json.dumps(play(a.folder, a.weights, a.map, a.options)))
    print(json.dumps(verdict(rows(a.folder)) if a.what == "result" else {"next": coming(rows(a.folder))}))  # fmt: skip


if __name__ == "__main__":
    main()
