"""AI Learning Lab, step 1: check recordings before anything learns from them (read-only; docs/learning-lab).

Reads lesson files and never changes them. Finds what makes bad lessons: black or blank pictures, a frozen picture for a
long time, lessons that are too short, one action only (nothing to learn), labels outside their allowed range.
Writes one report to .dev-data/learning-lab/<experiment>/inspect.json (a new folder; nothing is overwritten).

Formats it understands (each keeps its own reader; nothing is converted):
  open_world  devtools/open_world teach.py lessons: npz with pics (N,H,W,3) and acts (N,3: turn, walk, jump)
  mission     devtools/mission_bench.py recordings: npz with frames (N,H,W,3), acts (N,), events (N,6)

  python devtools/learning_lab/inspect_recordings.py --format open_world --input .dev-data/open_world/lessons --experiment ow-r1
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / ".dev-data" / "learning-lab"
MIN_STEPS, BLACK, FROZEN_RUN = 30, 8.0, 20


def _frozen_run(pics: np.ndarray) -> int:
    """Longest run of nearly identical consecutive pictures."""
    if len(pics) < 2:
        return 0
    small = pics[:, ::4, ::4].astype(np.int16)
    same = (np.abs(np.diff(small, axis=0)) > 6).mean(axis=(1, 2, 3)) < 0.002
    best = cur = 0
    for s in same:
        cur = cur + 1 if s else 0
        best = max(best, cur)
    return best + (1 if best else 0)


def read(path: Path, fmt: str):
    z = np.load(path, allow_pickle=False)  # never unpickle
    if fmt == "open_world":
        return z["pics"], z["acts"]
    if fmt == "mission":
        return z["frames"], z["acts"]
    raise ValueError(f"unknown format {fmt!r}")


def check_one(pics: np.ndarray, acts: np.ndarray, fmt: str) -> dict:
    n = len(pics)
    problems = []
    mean = pics.reshape(n, -1).mean(axis=1) if n else np.zeros(0)
    black = float((mean < BLACK).mean()) if n else 1.0
    frozen = _frozen_run(pics)
    if n < MIN_STEPS:
        problems.append(f"too short ({n} steps)")
    if black > 0.05:
        problems.append(f"{black:.0%} black pictures")
    if frozen >= FROZEN_RUN:
        problems.append(f"picture frozen for {frozen} steps")
    if len(acts) != n:
        problems.append(f"{n} pictures but {len(acts)} actions")
    if fmt == "open_world" and len(acts):
        turn = acts[:, 0]
        if np.abs(turn).max() > 180:
            problems.append("turn label outside -180..180")
        if len(np.unique(np.round(turn / 10))) < 2:
            problems.append("only one kind of turn: nothing to learn")
    if fmt == "mission" and len(acts) and len(np.unique(acts)) < 2:
        problems.append("only one action: nothing to learn")
    return {
        "steps": n,
        "black_share": round(black, 3),
        "longest_frozen": frozen,
        "problems": problems,
    }


def inspect(inp: Path, fmt: str) -> dict:
    files = sorted(Path(inp).glob("*.npz"))
    rows = {}
    for f in files:
        try:
            rows[f.stem] = check_one(*read(f, fmt), fmt)
        except (OSError, ValueError, KeyError) as e:
            rows[f.stem] = {"problems": [f"cannot read: {type(e).__name__}"]}
    bad = sorted(k for k, v in rows.items() if v["problems"])
    return {"schema": "learning-lab-inspect.v1", "format": fmt, "input": str(inp), "files": len(files),
            "bad": bad, "good": len(files) - len(bad), "per_file": rows}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--format", required=True, choices=["open_world", "mission"])
    ap.add_argument("--input", required=True)
    ap.add_argument(
        "--experiment", required=True, help="name of a NEW experiment folder"
    )
    a = ap.parse_args(argv)
    out = OUT / a.experiment
    if (out / "inspect.json").exists():
        raise SystemExit(
            f"{out}/inspect.json exists: use a new experiment name (nothing is overwritten)"
        )
    rep = inspect(Path(a.input), a.format)
    rep["made"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    out.mkdir(parents=True, exist_ok=True)
    (out / "inspect.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("files", "good", "bad")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
