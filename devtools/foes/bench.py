"""Does joining the ways help? Made-up minutes: enemies walk round her, the camera turns, each way misses and errs as measured (README.md; dev only).

python devtools/foes/bench.py --minutes 1-40 [--out result.json]"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from foes import Group, Sign, turn  # noqa: E402

VIEW, LOOK = 80.0, 0.25
#         found when it could be, how long a miss lasts (s), false ones a minute, how long those stay (s)
WAYS = {
    "bar": (17 / 19, 1.0, 0.5, 0.3),  # 17 of 19 real bars (PC, 2026-12-28)
    "mark": (0.85, 0.8, 4.0, 0.6),  # 28 real and 11 false in the first 40 finds
    "body": (0.68, 1.0, 1.0, 0.5),  # Xonotic's best network found 68 %
}


def stay(rng, now, share, mean):
    """A state that is true ``share`` of the time and changes about every ``mean`` seconds."""
    return rng.random() < share if rng.random() < LOOK / mean else now


def minute(seed, ways) -> dict:
    rng = np.random.default_rng(seed)
    g, cam, spin, foes, all_foes = Group(VIEW), rng.uniform(0, 360), 0.0, [], []
    false, right, there, wrong = [], 0, 0, 0
    for i in range(int(60 / LOOK)):
        t = i * LOOK
        spin = 0.8 * spin + rng.normal(0, 12)
        cam = (cam + spin * LOOK) % 360
        if rng.random() < LOOK / 12 and len(foes) < 4:
            foes.append({"way": rng.uniform(0, 360), "t": t, "until": t + rng.uniform(5, 20), "go": rng.normal(0, 10),
                         "bar": rng.random() < 0.7, "ok": {n: rng.random() < WAYS[n][0] for n in WAYS}})  # fmt: skip
            all_foes.append(foes[-1])
        foes = [f for f in foes if f["until"] > t]
        signs = {n: [] for n in ways}
        for f in foes:
            f["go"] = 0.95 * f["go"] + rng.normal(0, 4)
            f["way"] += f["go"] * LOOK
            f["bar"] = stay(
                rng, f["bar"], 0.7, 4
            )  # a bar shows only near, or once she was noticed
            d = turn(f["way"] - cam)
            for n in WAYS:
                f["ok"][n] = stay(rng, f["ok"][n], WAYS[n][0], WAYS[n][1])
                can = {
                    "bar": abs(d) < 36 and f["bar"],
                    "body": abs(d) < 37 and i % 3 == 0,
                    "mark": abs(d) > 40,
                }[n]
                if n in ways and can and f["ok"][n]:
                    e = rng.normal(0, 8 if n == "mark" else 1.5)
                    signs[n].append(
                        Sign(turn(d + e), None if n == "mark" else (0, 0, 1, 1))
                    )
        for n in WAYS:
            if rng.random() < WAYS[n][2] / 60 * LOOK:
                false.append(
                    [
                        n,
                        cam + rng.uniform(-36, 36)
                        if n != "mark"
                        else rng.uniform(0, 360),
                        t + rng.exponential(WAYS[n][3]),
                    ]
                )
        for n, way, until in false:
            if (
                n in ways
                and t <= until
                and (
                    n == "mark"
                    or (abs(turn(way - cam)) < 37 and (n != "body" or i % 3 == 0))
                )
            ):
                signs[n].append(
                    Sign(turn(way - cam), None if n == "mark" else (0, 0, 1, 1))
                )
        known = g.look(t, cam, signs)
        for f in foes:
            if t - f["t"] >= 1.0:
                there += 1
                right += any(abs(turn(k.way - f["way"])) <= 30 for k in known)
        foes_were = [
            f for f in all_foes if t - f["until"] <= 6
        ]  # one that has just gone may still be remembered
        bad = {
            id(k)
            for k in known
            if not any(abs(turn(k.way - f["way"])) <= 40 for f in foes_were)
        }
        wrong += len(bad)
    return {"right": right, "there": there, "wrong_s": wrong * LOOK}


def run(seeds, ways) -> dict:
    r = [minute(s, ways) for s in seeds]
    return {"known": round(sum(x["right"] for x in r) / sum(x["there"] for x in r), 3),
            "seconds_with_a_wrong_one_a_minute": round(sum(x["wrong_s"] for x in r) / len(r), 2)}  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutes", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    lo, hi = map(int, a.minutes.split("-"))
    seeds = range(lo, hi + 1)
    r = {
        "+".join(w): run(seeds, w)
        for w in (("bar",), ("bar", "mark"), ("bar", "body"), ("bar", "mark", "body"))
    }
    both, bar = r["bar+mark"], r["bar"]
    rules = {"bar+mark knows at least 0.75": both["known"] >= 0.75, "and 0.25 more than the bar alone": both["known"] - bar["known"] >= 0.25,
             "a wrong one at most 6 s a minute": both["seconds_with_a_wrong_one_a_minute"] <= 6}  # fmt: skip
    r = {"minutes": a.minutes, **r, "rules": rules, "PASS": all(rules.values())}
    print(json.dumps(r, indent=1))
    if a.out:
        if Path(a.out).exists():
            raise SystemExit("played already")
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    assert math.isclose(turn(270), -90)
    sys.exit(main())
