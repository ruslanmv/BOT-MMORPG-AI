"""Two ways of fighting at one place, taking turns: which one is better, and is that more than luck? Reads numbers only (README.md; dev only).

python devtools/fight_school/compare.py next --log fights.jsonl                  # which way is the next fight's turn
python devtools/fight_school/compare.py add --log fights.jsonl --place camp-1 --way focus --won yes --lost 0.12 --seconds 14 --enemies 2 --gap -12
python devtools/fight_school/compare.py judge --log fights.jsonl"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

WAYS, PAIRS, WORSE = ("today", "focus"), 20, 3


def read(log) -> list:
    f = Path(log)
    return (
        [
            json.loads(x)
            for x in f.read_text(encoding="utf-8-sig").splitlines()
            if x.strip()
        ]
        if f.exists()
        else []
    )


def points(r) -> float:
    """1 is a win without a scratch, 0 nothing gained and nothing lost, -1 beaten."""
    return (1.0 if r["won"] else 0.0) - min(1.0, max(0.0, float(r["lost"])))


def turn(rows) -> str:
    """Pairs, and who begins changes: tired enemies, evening light or a hurt team must not always hit the same way."""
    n, k = divmod(len(rows), 2)
    return WAYS[(n + k) % 2]


def judge(rows) -> dict:
    if any(r["way"] != turn(rows[:i]) for i, r in enumerate(rows)):
        return {"ok": False, "why": "the ways did not take turns as asked"}
    if len({r["place"] for r in rows}) > 1:
        return {"ok": False, "why": "more than one place"}
    n = len(rows) // 2
    by = {w: [r for r in rows[: 2 * n] if r["way"] == w] for w in WAYS}
    beaten = {w: sum(r["lost"] >= 0.6 for r in by[w]) for w in WAYS}
    out = {"ok": True, "pairs": n, **{w: {"won": sum(bool(r["won"]) for r in v), "lost_mean": round(float(np.mean([r["lost"] for r in v])), 3) if v else None} for w, v in by.items()}, "badly_hurt": beaten}  # fmt: skip
    if abs(beaten["today"] - beaten["focus"]) >= WORSE:
        bad = max(beaten, key=beaten.get)
        return {
            **out,
            "stop": True,
            "say": f"stop: '{bad}' was badly hurt {WORSE} times more often",
        }
    if n < PAIRS:
        return {
            **out,
            "stop": False,
            "say": f"go on: {PAIRS - n} pairs to go; no winner before that",
        }
    d = np.array([points(b) - points(a) for a, b in zip(by["today"], by["focus"])])
    signs = np.random.default_rng(0).choice([-1, 1], (20000, len(d)))
    p = float((np.abs((signs * d).mean(1)) >= abs(d.mean()) - 1e-12).mean())
    better = None if p >= 0.05 else "focus" if d.mean() > 0 else "today"
    return {**out, "stop": True, "focus_minus_today": round(float(d.mean()), 3), "by_luck": round(p, 3), "better": better, "say": f"'{better}' is better" if better else "no difference that is more than luck: today's way stays"}  # fmt: skip


def power(gain: float, spread: float = 0.35, times: int = 300) -> float:
    """How often 20 pairs would find a true difference of ``gain`` points."""
    r, found = np.random.default_rng(1), 0
    for _ in range(times):
        d = r.normal(gain, spread * 2**0.5, PAIRS)
        s = r.choice([-1, 1], (1000, PAIRS))
        found += (np.abs((s * d).mean(1)) >= abs(d.mean())).mean() < 0.05
    return round(found / times, 2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("next", "add", "judge"))
    ap.add_argument("--log", required=True)
    ap.add_argument("--place")
    ap.add_argument("--way", choices=WAYS)
    ap.add_argument("--won", choices=("yes", "no"))
    for k in ("lost", "seconds", "enemies", "gap"):
        ap.add_argument(f"--{k}", type=float)
    a = ap.parse_args(argv)
    rows = read(a.log)
    if a.cmd == "next":
        print(turn(rows))
    elif a.cmd == "judge":
        print(json.dumps(judge(rows)))
    else:
        if None in (a.place, a.way, a.won, a.lost) or not 0 <= a.lost <= 1:
            ap.error("add needs --place, --way, --won and --lost (0..1)")
        if a.way != turn(rows):
            raise SystemExit(f"it is the turn of '{turn(rows)}'")
        row = {
            "place": a.place,
            "way": a.way,
            "won": a.won == "yes",
            "lost": a.lost,
            "seconds": a.seconds,
            "enemies": a.enemies,
            "gap": a.gap,
        }
        with Path(a.log).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(judge([*rows, row])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
