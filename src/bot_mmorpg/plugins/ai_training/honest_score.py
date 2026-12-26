"""Honest scores for the model factory: a win rate always comes with its range, its errors and whether it is complete.

    python -m bot_mmorpg.plugins.ai_training.honest_score docs/bar-results/tune-r1/game-hard.jsonl --expect 10
    python -m bot_mmorpg.plugins.ai_training.honest_score A.jsonl --vs B.jsonl

Why (docs/TODO.md "Making the test honest", lessons from the Windows PC worker, 2026-12-24):
  * 8/10 happens about 1 time in 9 for an even pair: a 10-game score needs its range next to it (Wilson interval).
  * Two profiles that score 8/10 and 5/10 may not differ at all: compare them with an exact test (Fisher), not by eye.
  * A crashed, timed-out or failed-to-load game must never vanish: rows with an "error" (or a missing result) are
    counted and make the score INCOMPLETE; ``--expect`` also flags games that are missing altogether.
Reads the result rows the match runners already write (JSON lines): BAR (``a_won``), StarCraft II (``won``), Dota
(``winner``/``label`` is not a bot score and is ignored here). Pure standard library: it runs anywhere.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

WIN_KEYS = ("a_won", "won")


def wilson(wins: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """95 % Wilson score interval for a win rate (good for small samples, never outside [0, 1])."""
    if n <= 0:
        return (0.0, 1.0)
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def binomial_p_even(wins: int, n: int) -> float:
    """Two-sided p-value that a 50/50 pair would score at least this far from even (exact binomial)."""
    if n <= 0:
        return 1.0
    k = max(wins, n - wins)
    tail = sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n
    return round(min(1.0, 2 * tail if k * 2 != n else 1.0), 4)


def fisher_p(a_wins: int, a_n: int, b_wins: int, b_n: int) -> float:
    """Two-sided Fisher exact test: could A and B have the same win rate?"""
    total_w, n = a_wins + b_wins, a_n + b_n

    def prob(x: int) -> float:
        return math.comb(a_n, x) * math.comb(b_n, total_w - x) / math.comb(n, total_w)

    lo, hi = max(0, total_w - b_n), min(a_n, total_w)
    p_obs = prob(a_wins)
    p = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= p_obs * (1 + 1e-9))
    return round(min(1.0, p), 4)


def score_rows(
    rows: Iterable[Dict[str, Any]], expect: Optional[int] = None
) -> Dict[str, Any]:
    """Wins, games, errors and the honest summary of one profile's result rows."""
    rows = list(rows)
    errors, played, wins = [], 0, 0
    for r in rows:
        key = next((k for k in WIN_KEYS if k in r), None)
        if r.get("error") or key is None or r.get(key) is None:
            errors.append(r.get("error") or "no result")
            continue
        played += 1
        wins += 1 if r[key] else 0
    missing = max(0, (expect or 0) - len(rows))
    low, high = wilson(wins, played)
    complete = not errors and not missing
    return {
        "wins": wins,
        "played": played,
        "win_rate": round(wins / played, 4) if played else None,
        "range95": [low, high],
        "p_if_even": binomial_p_even(wins, played),
        "errors": len(errors),
        "error_reasons": sorted(set(map(str, errors))),
        "missing": missing,
        "complete": complete,
        "verdict": ("COMPLETE" if complete else "INCOMPLETE")
        + f": {wins}/{played} won, 95% range {low:.0%}-{high:.0%}"
        + (f", {len(errors)} error(s)" if errors else "")
        + (f", {missing} missing" if missing else ""),
    }


def compare(
    a: Dict[str, Any], b: Dict[str, Any], alpha: float = 0.05
) -> Dict[str, Any]:
    """Is A really better than B, or could the gap be luck?"""
    p = fisher_p(a["wins"], a["played"], b["wins"], b["played"])
    better = (a["win_rate"] or 0) > (b["win_rate"] or 0)
    real = p < alpha and a["complete"] and b["complete"]
    if not (a["complete"] and b["complete"]):
        word = "no decision: a score is incomplete"
    elif real:
        word = "A is better" if better else "B is better"
    else:
        word = "no real difference (could be luck)"
    return {"p_same_rate": p, "real_difference": real, "verdict": word}


def load_rows(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "results",
        nargs="+",
        help="result files (JSON lines); several files of one profile are pooled",
    )
    ap.add_argument(
        "--vs",
        nargs="+",
        default=None,
        help="result files of the profile to compare against",
    )
    ap.add_argument(
        "--expect",
        type=int,
        default=None,
        help="games that should be there (flags missing ones)",
    )
    a = ap.parse_args(argv)
    rows = [r for p in a.results for r in load_rows(Path(p))]
    out: Dict[str, Any] = {"A": score_rows(rows, a.expect)}
    if a.vs:
        out["B"] = score_rows([r for p in a.vs for r in load_rows(Path(p))], a.expect)
        out["compare"] = compare(out["A"], out["B"])
    print(json.dumps(out, indent=1))
    return (
        0
        if all(
            v.get("complete", True)
            for v in out.values()
            if isinstance(v, dict) and "complete" in v
        )
        else 3
    )


if __name__ == "__main__":
    raise SystemExit(main())
