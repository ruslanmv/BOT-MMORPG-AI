"""What do our finished walks already teach? Sorts every second of the explorer's notes into six kinds and compares with the owner's targets.

    python devtools/nav_data/stock.py RUNS_FOLDER [...] [--videos FOLDER_WITH_RECORDINGS] [--list walks.jsonl] [--route-runs NAME ...]

Reads notes only (steps.jsonl, not_walking.jsonl). No picture is opened, nothing is sent, and it prints counts only. ``--list`` writes a private list
(run, second, kind) from which pictures can be cut later. Each second counts once, for the first kind that fits:

  recovery    from letting go of a rock until 8 s after it
  obstacle    3 s before she let go, or the notes say she stood against something
  other_way   she had just met an obstacle and got away from it another way (8 map pixels in 10 s, no let-go)
  route       following a path, or a run named with --route-runs (the notes do not say that a route was drawn), and moving
  walking     moving, nothing special
  (left out)  standing, no place known, a gap in the notes

The notes come once a second, so a short bump between two notes is missed. Cliffs are NOT counted: the notes cannot tell a fall from a hit. ``health_lost_to_look_at`` says how many places a person would have to look at.
Pictures next to each other are nearly the same. So the table says seconds and runs too, not only pictures."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

HZ = 10  # pictures a second in the owner's plan
# the owner's first targets, in pictures (2026-12-28); guesses to start with, not proven needs
GOAL = {"walking": 30000, "obstacle": 15000, "cliff": 10000, "recovery": 10000, "route": 20000, "other_way": 15000}  # fmt: skip
VIDEO = {".mp4", ".mkv", ".mov", ".webm"}
AFTER_S, BEFORE_S, TRY_S = 8.0, 3.0, 2.5
AWAY_PX, AWAY_S, MOVED_PX, TURN = 8.0, 10.0, 1.0, 45


def lines(f: Path) -> list:
    out = []
    for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if f.exists() else ():  # fmt: skip
        try:
            r = json.loads(x)
        except ValueError:  # the last line may be half written
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def part(run: str) -> str:
    """Whole runs go to "test" (one in five) or "train", by their name, so it never changes and no walk is in both."""
    return "test" if int(hashlib.sha256(run.encode()).hexdigest(), 16) % 5 == 0 else "train"  # fmt: skip


def seconds(rows, falls, on_route=False) -> list:
    """[(second, kind)] of one run. ``rows``: steps.jsonl, about one a second. ``falls``: not_walking.jsonl, one for each let-go."""
    rows = sorted((r for r in rows if r.get("at") and isinstance(r.get("t"), (int, float))), key=lambda r: r["t"])  # fmt: skip
    offs = [(e["t"], e["t"] + TRY_S * max(1, len(e.get("scores", [])) - 1)) for e in falls if isinstance(e.get("t"), (int, float))]  # fmt: skip
    out = {}
    for a, b in offs:  # there are no notes while she comes off a rock, but the recording has it
        for t in range(int(a), int(math.ceil(b)) + 1):
            out[t] = "recovery"
    bumps = [r["t"] for r in rows if str(r.get("detect", "")).startswith(("walking against", "stuck"))]  # fmt: skip
    way_round = set()
    for b in bumps:
        at = next(r for r in rows if r["t"] == b)
        for r in rows:
            if not b < r["t"] <= b + AWAY_S or any(b < a <= r["t"] for a, _ in offs):
                continue
            turned = at.get("way") is not None and r.get("way") is not None and abs((r["way"] - at["way"] + 180) % 360 - 180) >= TURN  # fmt: skip
            if turned and math.dist(r["at"], at["at"]) >= AWAY_PX:
                way_round |= {int(q["t"]) for q in rows if b < q["t"] <= r["t"]}
                break
    for k, r in enumerate(rows):
        t = r["t"]
        if int(t) in out:
            continue
        before = rows[k - 1] if k else None
        moving = before is not None and 0 < t - before["t"] <= 2.5 and math.dist(r["at"], before["at"]) >= MOVED_PX * (t - before["t"])  # fmt: skip
        if any(b < t <= b + AFTER_S for _, b in offs):
            kind = "recovery"
        elif t in bumps or any(0 <= a - t <= BEFORE_S for a, _ in offs):
            kind = "obstacle"
        elif int(t) in way_round and r.get("keys"):
            kind = "other_way"
        elif not (moving and r.get("keys")):
            kind = "left_out"
        else:
            kind = "route" if on_route or r.get("road") else "walking"
        out[int(t)] = kind
    return sorted(out.items())


def hurt(rows) -> int:
    """How often her health dropped by more than 5 % between two notes: a fall, a hit, anything."""
    hp = [r["health"] for r in rows if isinstance(r.get("health"), (int, float))]
    return sum(a - b > 0.05 for a, b in zip(hp, hp[1:]))


def stock(folders, videos=None, route_runs=()) -> tuple:
    films = {p.stem for p in Path(videos).rglob("*") if p.suffix.lower() in VIDEO} if videos else None  # fmt: skip
    runs = sorted({f.parent for top in folders for f in Path(top).rglob("steps.jsonl")})
    s, n_runs, test, listed, looks, used, twice = Counter(), Counter(), Counter(), [], 0, 0, set()  # fmt: skip
    for run in runs:
        if run.name in twice or (films is not None and run.name not in films):
            continue
        twice.add(run.name)
        rows = lines(run / "steps.jsonl")
        found = seconds(rows, lines(run / "not_walking.jsonl"), run.name in route_runs)  # fmt: skip
        used, looks = used + bool(found), looks + hurt(rows)
        kinds = Counter(k for _, k in found)
        s.update(kinds)
        n_runs.update(kinds.keys())
        if part(run.name) == "test":
            test.update(kinds)
        listed += [{"run": run.name, "t": t, "kind": k, "part": part(run.name)} for t, k in found if k != "left_out"]  # fmt: skip
    table = {k: {"seconds": s[k], "runs": n_runs[k], "seconds_for_the_test": test[k], "pictures": s[k] * HZ, "goal": g,
                 "share_of_goal": round(s[k] * HZ / g, 2)} for k, g in GOAL.items() if k != "cliff"}  # fmt: skip
    table["cliff"] = {"seconds": None, "goal": GOAL["cliff"], "health_lost_to_look_at": looks}  # fmt: skip
    say = {"runs": used, "with_a_recording_only": films is not None, "kinds": table, "seconds_left_out": s["left_out"],
           "missing": [k for k, v in table.items() if not v["seconds"] or v["pictures"] < v["goal"]]}  # fmt: skip
    return say, listed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--videos", help="count only runs with a recording of the same name")  # fmt: skip
    ap.add_argument("--list", help="write run, second and kind; private, under .dev-data")  # fmt: skip
    ap.add_argument("--route-runs", nargs="*", default=(), help="runs that walked a drawn route")  # fmt: skip
    a = ap.parse_args(argv)
    if a.list and ".dev-data" not in Path(a.list).resolve().parts:
        ap.error("--list: only under a .dev-data folder")
    say, listed = stock(a.folders, a.videos, a.route_runs)
    if a.list:
        Path(a.list).parent.mkdir(parents=True, exist_ok=True)
        Path(a.list).write_text("".join(json.dumps(x) + "\n" for x in listed), encoding="utf-8")  # fmt: skip
    print(json.dumps(say))
    for k, v in say["kinds"].items():
        n = "not known" if v["seconds"] is None else f"{v['pictures']:>7} of {v['goal']} pictures, {v['seconds']} s, {v['runs']} runs"  # fmt: skip
        print(f"{k:10s} {n}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
