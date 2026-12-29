"""The exam of step A (PLAN.md): plain against schooled eyes in worlds nobody looked at. Runs once.

    python devtools/open_datasets/exam.py --runs <folder with plain-20-0 ... schooled-100-2> --data <walks> --worlds 21121-21160 --out result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_obstacles"))

KINDS, AMOUNTS, SEEDS = ("plain", "schooled"), (20, 100), (0, 1, 2)
BETTER, NOT_WORSE, SURE, DRAWS, ENOUGH = 0.02, 0.005, 0.95, 2000, 60


def auc(p, shut) -> float:
    a, b = np.sort(p[shut == 0]), p[shut == 1]
    lo, hi = np.searchsorted(a, b, "left"), np.searchsorted(a, b, "right")
    return float((lo + hi).sum() / 2 / (len(a) * len(b)))


def mean_auc(answers: dict, shut, kind: str, amount: int, pick=slice(None)) -> float:
    return float(np.mean([auc(answers[kind, amount, s][pick], shut[pick]) for s in SEEDS]))  # fmt: skip


def decide(answers: dict, shut, world, seed: int = 0) -> dict:
    """``answers[kind, amount, seed]``: how closed each way looked. Whole worlds are drawn, pictures of one world are alike."""
    gain = {n: mean_auc(answers, shut, "schooled", n) - mean_auc(answers, shut, "plain", n) for n in AMOUNTS}  # fmt: skip
    few = AMOUNTS[0]
    dice, places = np.random.default_rng(seed), [np.flatnonzero(world == w) for w in np.unique(world)]  # fmt: skip
    above = []
    while len(above) < DRAWS:
        k = np.concatenate([places[i] for i in dice.integers(len(places), size=len(places))])  # fmt: skip
        if 0 < shut[k].sum() < len(k):
            above.append(mean_auc(answers, shut, "schooled", few, k) > mean_auc(answers, shut, "plain", few, k))  # fmt: skip
    sure = float(np.mean(above))
    rules = {"better with few lessons": gain[few] >= BETTER, "sure of it": sure >= SURE,
             "not worse with many": gain[AMOUNTS[1]] >= -NOT_WORSE}  # fmt: skip
    closed = int(shut.sum())
    verdict = "cannot be said" if closed < ENOUGH else "passed" if all(rules.values()) else "failed"  # fmt: skip
    return {"verdict": verdict, "rules": rules, "gain": {str(k): round(v, 4) for k, v in gain.items()}, "sure": round(sure, 3),
            "auc": {f"{k}-{n}": round(mean_auc(answers, shut, k, n), 4) for k in KINDS for n in AMOUNTS},
            "pictures": len(shut), "closed": closed}  # fmt: skip


def main() -> None:
    import torch
    from way_eyes import judge, load, numbers, pictures

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for k in ("--runs", "--data", "--worlds", "--out"):
        ap.add_argument(k, required=True)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the exam is taken once")
    every = [(k, n, s) for k in KINDS for n in AMOUNTS for s in SEEDS]
    files = {q: Path(a.runs) / "-".join(map(str, q)) / "way_eyes.pt" for q in every}
    missing = [str(f) for q, f in files.items() if not (f.parent / "done").exists()]
    if missing:
        raise SystemExit(f"not trained completely: {missing}")
    torch.set_num_threads(2)
    x, way, shut, rows = pictures(a.data, a.worlds)
    shut, world = shut.numpy(), np.array([Path(r["path"]).parent.name for r in rows])
    answers, single = {}, {}
    for q, f in files.items():
        (m,), limit, _ = load(f)
        answers[q] = judge(m, x, way)
        single["-".join(map(str, q))] = numbers(answers[q], shut, limit)
    r = decide(answers, shut, world) | {"single": single}
    out.write_text(json.dumps(r, indent=1))
    print(json.dumps({k: v for k, v in r.items() if k != "single"}, indent=1))


if __name__ == "__main__":
    main()
