"""The one final test of the Speed Dreams driver (rule: docs/speed-dreams-task.md). It runs once for each frozen version.

    python devtools/speed_dreams/final.py freeze WEIGHTS.txt    # copies the weights, writes the sha256 of everything
    python devtools/speed_dreams/final.py run                   # refuses when a file changed or a result already exists
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sd  # noqa: E402
import tracks  # noqa: E402

ROOT = HERE.parents[1]
OUT = ROOT / "docs/speed-dreams-results"
FROZEN, RESULT = OUT / "frozen.json", OUT / "final.json"
WEIGHTS = sd.ROOT / "frozen/driver-weights.txt"  # never in git: the private backup on Hugging Face has it, by its sha256
FILES = [WEIGHTS, sd.DRIVER, *(HERE / n for n in ("sd.py", "tracks.py", "final.py")), HERE.parent / "torcs/tracks.py", ROOT / "docs/speed-dreams-results/game-drivers.json"]
NEW_ROADS, FIRST_SEED = 20, 9501


def hashes() -> dict:
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in FILES}


def verdict(rows) -> dict:
    """The rule, from the table alone. A race that did not finish has no time (None)."""

    def wins(r):
        return r["ours"] is not None and sum(t is None or r["ours"] < t for t in r["game"].values()) >= 2

    game, new = [r for r in rows if "/gen-" not in r["track"]], [r for r in rows if "/gen-" in r["track"]]
    finished = sum(r["ours"] is not None for r in rows)
    both = [r["ours"] / r["before"] for r in rows if r["ours"] and r["before"]]
    out = {"finished": finished, "of": len(rows), "game_tracks_won": sum(map(wins, game)), "new_roads_won": sum(map(wins, new)),
           "time_to_before": round(sum(both) / max(1, len(both)), 4)}  # fmt: skip
    right = len(game) == 6 and len(new) == NEW_ROADS
    out["passed"] = bool(right and finished == len(rows) and out["game_tracks_won"] >= 4 and out["new_roads_won"] >= 14 and both and out["time_to_before"] < 1)
    return out


def run() -> dict:
    if RESULT.exists():
        raise SystemExit("the final was already run for this version")
    if json.loads(FROZEN.read_text()) != hashes():
        raise SystemExit("something changed after the freeze")
    sd.build()
    times, names, seed = dict(tracks.times()), list(tracks.split()["final"]), FIRST_SEED
    found: list = []
    while len(found) < NEW_ROADS:  # the first 20 roads that all three game drivers finish
        more = tracks.generate(range(seed, seed + 8))
        seed += 8
        jobs = [(n, d, i) for n in more for d, i in tracks.GAME_DRIVERS.items()]
        for (n, d, _), r in zip(jobs, sd.many([lambda b, n=n, d=d, i=i: b.stock(n.split("/")[1], n.split("/")[0], d, i) for n, d, i in jobs])):
            times.setdefault(n, {})[d] = r["time"] if r["why"] == "finished" else None
        found += [n for n in more if all(times[n].values())]
    names += found[:NEW_ROADS]
    jobs = [(n, net) for n in names for net in (WEIGHTS, None)]
    got = sd.many([lambda b, n=n, w=w: b.ours(n.split("/")[1], n.split("/")[0], w, 3) for n, w in jobs])
    if any(r["why"] == "error" for r in got):  # our own tool failed: that is not a race
        raise SystemExit(f"a race did not start: {[r for r in got if r['why'] == 'error'][:2]}")
    rows = []
    for k, n in enumerate(names):
        a, b = got[2 * k], got[2 * k + 1]
        rows.append({"track": n, "ours": a["time"] if a["why"] == "finished" else None, "why": a["why"], "damage": a["damage"], "off_road_s": a["off"],
                     "before": b["time"] if b["why"] == "finished" else None, "game": times[n]})  # fmt: skip
    return {"verdict": verdict(rows), "races": rows}


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        WEIGHTS.parent.mkdir(exist_ok=True)
        shutil.copy(sys.argv[2], WEIGHTS)
        FROZEN.write_text(json.dumps(hashes(), indent=1) + "\n")
        print(FROZEN.read_text())
    else:
        result = run()
        RESULT.write_text(json.dumps(result, indent=1) + "\n")
        print(json.dumps(result["verdict"]))
