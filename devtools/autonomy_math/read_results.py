"""Print the answers to the questions in docs/autonomy-math-results/README.md.   python read_results.py FOLDER (raw rows: Hugging Face, see the README there)"""

import json
import math
import statistics as st
import sys
from itertools import product
from pathlib import Path


def rows(p: Path) -> list:
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def at_least(wins: int, n: int, sure: float = 0.95) -> float:
    """Smallest true win rate that still fits `wins` of `n` (one-sided Clopper-Pearson)."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        tail = sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(wins, n + 1))
        lo, hi = (p, hi) if tail < 1 - sure else (lo, p)
    return lo


def sign_flip(d: list) -> float:
    """One-sided p-value: how often is the mean at least this large if every sign were a coin flip?"""
    s = sum(d)
    return sum(sum(x * y for x, y in zip(d, q)) >= s - 1e-9 for q in product((1, -1), repeat=len(d))) / 2 ** len(d)


def main() -> None:
    folder = Path(sys.argv[1])
    n = rows(folder / "nudge.jsonl")
    by = {h: [r for r in n if r["how"] == h] for h in ("same", "replay", "look")}
    for h, r in by.items():
        if not r:
            continue
        ok = sum(x["goal_after"] is not None for x in r)
        print(f"{h}: goal again in {ok} of {len(r)}; drift in m (median, 90 %):", end=" ")
        for k in ("5", "10", "20", "30", "40", "50"):
            v = sorted(x["drift_m"][k] for x in r if k in x["drift_m"])
            print(f"{int(k) / 10:g}s {st.median(v):.2f}/{v[int(0.9 * (len(v) - 1))]:.1f}", end="  ")
        print()
    if by["same"]:
        exact = all(x["goal_after"] == x["goal_step"] - x["from"] and not any(x["drift_m"].values()) for x in by["same"])
        both = list(zip(by["replay"], by["look"]))
        print(
            "deterministic:",
            exact,
            "| only look scored:",
            sum(a["goal_after"] is None and b["goal_after"] is not None for a, b in both),
            "| only replay scored:",
            sum(b["goal_after"] is None and a["goal_after"] is not None for a, b in both),
        )
    p = rows(folder / "plan.jsonl")
    for level in sorted({r["level"] for r in p}):
        base = {r["seed"]: r for r in p if r["mode"] == "base" and r["level"] == level}
        for mode in ("base", "fair", "oracle"):
            m = {r["seed"]: r for r in p if r["mode"] == mode and r["level"] == level}
            if not m:
                continue
            w, d = sum(r["ours"] > r["theirs"] for r in m.values()), sum(r["ours"] == r["theirs"] for r in m.values())
            diff = [(m[s]["ours"] - m[s]["theirs"]) - (base[s]["ours"] - base[s]["theirs"]) for s in m if s in base]
            print(
                f"{level} {mode}: {w}-{d}-{len(m) - w - d}, goals {sum(r['ours'] for r in m.values())}:{sum(r['theirs'] for r in m.values())}",
                "" if mode == "base" else f"| per match vs base {st.mean(diff):+.2f} {diff}, p={sign_flip(diff):.3f}",
            )
    print(
        "20 of 20 wins means a true win rate of at least",
        round(at_least(20, 20), 3),
        "| 12 of 20:",
        round(at_least(12, 20), 3),
        "| 10 of 10:",
        round(at_least(10, 10), 3),
        "| 5 of 10:",
        round(at_least(5, 10), 3),
    )


if __name__ == "__main__":
    main()
