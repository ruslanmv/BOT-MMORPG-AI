"""Many practice matches at once (one process per core): compare controllers or numbers on practice seeds only.

.dev-data/sims/venv-gfootball/bin/python devtools/gfootball/practice.py --agent agent_v6 --level easy --seeds 1-24 [--set shot_d=0.3]
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
FINAL = range(5001, 5021)  # used once, only by duel.py after the freeze


def one(job):
    module, params, level, seed = job
    import duel

    ctrl = importlib.import_module(module)
    if params:
        ctrl.P.update(params)
    return duel.play(level, seed, "agent", ctrl)


def matches(pool, module, params, level, seeds):
    if any(s in FINAL for s in seeds):
        raise SystemExit("those seeds are kept for the final test")
    return list(pool.imap_unordered(one, [(module, params, level, s) for s in seeds]))


def summary(rows) -> dict:
    n = len(rows)
    w = sum(r["ours"] > r["theirs"] for r in rows)
    d = sum(r["ours"] == r["theirs"] for r in rows)
    ours, theirs = sum(r["ours"] for r in rows), sum(r["theirs"] for r in rows)
    return {"n": n, "won": w, "drawn": d, "lost": n - w - d, "goals": f"{ours}:{theirs}",
            "gd": round((ours - theirs) / n, 2)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="agent_v6")
    ap.add_argument("--level", default="easy")
    ap.add_argument("--seeds", default="1-24")
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split("-"))
    params = {k: float(v) for k, v in (s.split("=") for s in a.set)}
    with Pool(a.jobs, maxtasksperchild=20) as pool:
        for level in a.level.split(","):
            rows = matches(pool, a.agent, params, level, range(lo, hi + 1))
            print(a.agent, params or "", level, json.dumps(summary(rows)), flush=True)


if __name__ == "__main__":
    main()
