"""AI Learning Lab, step 3: is the new model really better? (read-only; docs/learning-lab/architecture.md)

Compares two test runs given as results.jsonl files (one row per episode with a seed and a pass field such as
"arrived", "won" or "finished"). Only seeds present in BOTH runs are compared, so a different world set cannot fake
a gain. Reports the success rate of each with a 95% Wilson interval, the paired wins/losses per seed and an exact
two-sided sign test (McNemar) on the seeds where they differ.

Verdict words: "better" only when the new run wins more paired seeds AND the sign test p < 0.05; "worse" the same way
round; otherwise "not shown". This never replaces a task's own pass rule: it only stops a lucky rerun from looking like
progress. Writes nothing unless --experiment is given (then a new folder under .dev-data/learning-lab/).

  python devtools/learning_lab/compare_runs.py OLD/results.jsonl NEW/results.jsonl --field arrived
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / ".dev-data" / "learning-lab"


def load(path: Path, field: str) -> dict:
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if "seed" in r and field in r:
            rows[r["seed"]] = bool(r[field])
    return rows


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 3), round(min(1.0, c + h), 3))


def sign_test(wins: int, losses: int) -> float:
    """Exact two-sided binomial test with p=0.5 on the discordant pairs."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return round(min(1.0, 2 * tail), 4)


def compare(old: dict, new: dict) -> dict:
    seeds = sorted(set(old) & set(new))
    wins = sum(1 for s in seeds if new[s] and not old[s])
    losses = sum(1 for s in seeds if old[s] and not new[s])
    ko, kn, n = sum(old[s] for s in seeds), sum(new[s] for s in seeds), len(seeds)
    p = sign_test(wins, losses)
    verdict = "not shown"
    if wins > losses and p < 0.05:
        verdict = "better"
    elif losses > wins and p < 0.05:
        verdict = "worse"
    return {
        "schema": "learning-lab-compare.v1",
        "paired_seeds": n,
        "only_in_old": len(set(old) - set(new)),
        "only_in_new": len(set(new) - set(old)),
        "old": {
            "passed": ko,
            "rate": round(ko / n, 3) if n else None,
            "wilson95": wilson(ko, n),
        },
        "new": {
            "passed": kn,
            "rate": round(kn / n, 3) if n else None,
            "wilson95": wilson(kn, n),
        },
        "new_wins": wins,
        "new_losses": losses,
        "sign_test_p": p,
        "verdict": verdict,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument(
        "--field",
        default="arrived",
        help="pass field in each row (arrived, won, finished, ...)",
    )
    ap.add_argument(
        "--experiment",
        help="also save the report in a NEW folder under .dev-data/learning-lab/",
    )
    a = ap.parse_args(argv)
    rep = compare(load(Path(a.old), a.field), load(Path(a.new), a.field))
    rep.update(old_file=str(a.old), new_file=str(a.new), field=a.field)
    if a.experiment:
        out = OUT / a.experiment
        if (out / "compare.json").exists():
            raise SystemExit(
                f"{out}/compare.json exists: use a new experiment name (nothing is overwritten)"
            )
        rep["made"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        out.mkdir(parents=True, exist_ok=True)
        (out / "compare.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
