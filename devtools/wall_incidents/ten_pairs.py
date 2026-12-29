"""Ten pairs with and without the way eyes, and whether they pass. Plan and rule: TEN_PAIRS.md. On the PC only, with the owner there: "run" plays the game through drive_explore.py; "next", "note" and "result" only read and write notes.

    python devtools/wall_incidents/ten_pairs.py next
    python devtools/wall_incidents/ten_pairs.py run -- <drive_explore options, without --out, --memory, --seconds, --way-eyes>
    python devtools/wall_incidents/ten_pairs.py note RUN_NUMBER --stepped-in 0 [--killed-by-fall]      # after EVERY run, also with 0
    python devtools/wall_incidents/ten_pairs.py result

Built on outdoor_map/checks/way_eyes_pairs.py (same start, same saved map, order fixed before the first run); its six pairs and their folder stay untouched."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map" / "checks")]
import way_eyes_pairs as six  # noqa: E402
from incidents import NEAR_PX, SAME_WAY, lines, off  # noqa: E402

# drawn by lot on 2026-12-29 (Italy), before any run: does the pair begin with the eyes?
EYES_FIRST = (True, True, True, False, False, False, False, True, False, True)
SETUP = {"PLACES": tuple("ABCDE"), "PAIRS": 10, "SECONDS": 360, "EYES_FIRST": EYES_FIRST, "LONG_ENOUGH": 4.0, "REPEATS": 2}  # fmt: skip
ENOUGH_AGAIN = (
    8  # so many "again at a known place" without the eyes, or that row cannot be judged
)

# Written 2026-12-29 before any run. The runs of today's explorer must show enough to compare with, or nothing is said.
# Live she had 2 to 3 wall encounters and 8 to 16 new squares a minute, so in an hour far more than this:
ENOUGH_ROCKS, ENOUGH_NEW = 40, 240


def must_stop(folder: Path) -> str | None:
    """The two stops of TEN_PAIRS.md. A deadly fall once noted stays noted."""
    f = folder / "notes.jsonl"
    if any(r.get("killed_by_fall") for r in (lines(f) if f.exists() else [])):
        return "stopped for good: a fall killed her"
    low = [
        r for r in six.rows(folder) if r["eyes"] and "health is low" in r["stopped"]
    ]
    if len(low) >= 2:
        return "stopped for good: health at the stop limit twice with the eyes"
    return None


def again(run: Path) -> int:
    """Rocks within 10 map pixels of an earlier one of this run, walking the same way (50 degrees), however short the time between."""
    notes = [
        r
        for r in lines(run / "steps.jsonl")
        if r.get("at") and r.get("way") is not None
    ]
    n, earlier = 0, []
    for e in lines(run / "not_walking.jsonl"):
        r = next((r for r in reversed(notes) if 0 <= e["t"] - r["t"] <= 3.0), None)
        if r:
            n += any(
                np.hypot(*np.subtract(r["at"], q["at"])) <= NEAR_PX
                and off(r["way"], q["way"]) <= SAME_WAY
                for q in earlier
            )
            earlier.append(r)
    return n


def verdict(folder: Path) -> dict:
    done = six.rows(folder)
    f = folder / "notes.jsonl"
    said = {
        r["run"]: r for r in (lines(f) if f.exists() else [])
    }  # the newest note of a run counts
    use = [p for p in six.pairs(done) if six.good(p)]
    ties = 0
    sums, better = (
        {
            True: dict.fromkeys(("minutes", "climbs", "again", "new", "stepped_in"), 0)
            for _ in (0,)
        },
        0,
    )
    sums[False] = dict(sums[True])
    for _, a, b in use:
        w, o = (a, b) if a["eyes"] else (b, a)
        for r in (w, o):
            t = sums[r["eyes"]]
            for k, v in (
                ("minutes", r["minutes"]),
                ("climbs", r["climbs"]),
                ("new", r["new"]),
                ("again", again(folder / f"run-{r['run']:02d}")),
                ("stepped_in", said.get(r["run"], {}).get("stepped_in", 0)),
            ):
                t[k] += v
        x, y = w["climbs"] / w["minutes"], o["climbs"] / o["minutes"]
        # fewer rocks counts only if she still explored: at least half her partner's new ground
        walked = w["new"] / w["minutes"] >= 0.5 * o["new"] / o["minutes"] and w["new"]
        better += bool(x < y and walked)
        ties += x == y
    w, o = sums[True], sums[False]
    # in every run, counted pair or not; a later note does not undo it
    killed = len(
        {
            r["run"]
            for r in (lines(f) if f.exists() else [])
            if r.get("killed_by_fall")
        }
    )
    out = {"pairs": len(use), "better_pairs": better, "ties": ties, "with": w, "without": o, "killed_by_fall": killed,
           "ended_early": {name: [r["stopped"] for r in done if r["eyes"] is e and r["minutes"] < SETUP["LONG_ENOUGH"]] for name, e in (("with", True), ("without", False))}}  # fmt: skip
    if len(use) == SETUP["PAIRS"]:

        def rate(t, k):
            return t[k] / t["minutes"]

        out["points"] = {
            "half the wall encounters": rate(w, "climbs") <= 0.5 * rate(o, "climbs"),
            "a quarter of the known places": rate(w, "again") <= 0.25 * rate(o, "again")
            if o["again"] >= ENOUGH_AGAIN
            else "too few to say",
            "95 % of the new ground": rate(w, "new") >= 0.95 * rate(o, "new"),
            "half the help by a person": rate(w, "stepped_in")
            <= 0.5 * rate(o, "stepped_in"),
            "nobody killed by a fall": killed == 0,
            "8 of 10 pairs better": better >= 8,
        }
        silent = [r["run"] for p in use for r in p[1:] if r["run"] not in said]
        out["too_little"] = [
            why
            for bad, why in (
                (o["climbs"] < ENOUGH_ROCKS, "wall encounters without the eyes"),
                (o["new"] < ENOUGH_NEW, "new ground without the eyes"),
                (o["again"] < ENOUGH_AGAIN, "known places without the eyes"),
                (silent, f"notes, missing for runs {silent}"),
            )
            if bad
        ]
        failed = any(v is False for v in out["points"].values())
        nothing = o["climbs"] < ENOUGH_ROCKS or o["new"] < ENOUGH_NEW
        # too little to compare with: neither a pass nor a fail, except what is bad by itself
        if killed or (failed and not nothing):
            out["verdict"] = "failed"
        else:
            out["verdict"] = "cannot be said" if out["too_little"] else "passed"
    if must_stop(folder):
        out |= {"verdict": "failed", "stop": must_stop(folder)}
    if "verdict" in out:
        out["passed"] = out["verdict"] == "passed"
    return out


def note(folder: Path, run: int, stepped_in: int, killed: bool) -> None:
    if run not in {r["run"] for r in six.rows(folder)}:
        raise SystemExit("there is no such run")
    with (folder / "notes.jsonl").open("a") as f:
        f.write(
            json.dumps({"run": run, "stepped_in": stepped_in, "killed_by_fall": killed})
            + "\n"
        )


def main(argv=None) -> None:
    for k, v in SETUP.items():
        setattr(six, k, v)
    dev = six.REPO / ".dev-data"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["next", "run", "note", "result"])
    ap.add_argument("--folder", type=Path, default=dev / "ten_pairs")
    ap.add_argument(
        "--weights", type=Path, default=dev / "outdoor_obstacles" / "way_eyes.pt"
    )
    ap.add_argument(
        "--map", type=Path, default=dev / "game_sessions" / "memory" / "main"
    )
    ap.add_argument("--stepped-in", type=int, default=0)
    ap.add_argument("--killed-by-fall", action="store_true")
    ap.add_argument("options", nargs="*")
    a = ap.parse_args(argv)
    stop = must_stop(a.folder)
    if a.what == "run":
        if stop:
            raise SystemExit(stop)
        print(json.dumps(six.play(a.folder, a.weights, a.map, a.options)))
    if a.what == "note":
        note(a.folder, int(a.options[0]), a.stepped_in, a.killed_by_fall)
    print(
        json.dumps(
            verdict(a.folder)
            if a.what == "result"
            else {"next": None, "stop": stop}
            if (stop := must_stop(a.folder))
            else {"next": six.coming(six.rows(a.folder))}
        )
    )


if __name__ == "__main__":
    main()
