"""Judge the physics experiment by the rule in docs/autonomous-model-design.md: python physics_verdict.py results.jsonl"""

import collections
import json
import sys

import numpy as np

PLAYERS = ("keys", "physics", "full")


def judge(rows, a="full", b="keys", draws=2000) -> dict:
    out, r = {}, np.random.default_rng(0)
    for n in sorted({x["lessons"] for x in rows}):
        worlds = collections.defaultdict(list)
        for x in rows:
            if x["lessons"] == n:
                worlds[x["world"]].append((x[a] == "arrived") - (x[b] == "arrived"))
        d = np.array([np.mean(v) for v in worlds.values()])
        more = d[r.integers(0, len(d), (draws, len(d)))].mean(1)
        out[n] = {k: dict(collections.Counter(x[k] for x in rows if x["lessons"] == n)) for k in PLAYERS}  # fmt: skip
        out[n] |= {"more_of_100": round(100 * d.mean(), 1), "above_zero": round(float((more > 0).mean()), 3)}  # fmt: skip
    ok = out[1000]["more_of_100"] >= 20 and out[1000]["above_zero"] >= 0.95 and out[3000]["more_of_100"] >= 0  # fmt: skip
    return {"helps": bool(ok), "lessons": out}


if __name__ == "__main__":
    print(json.dumps(judge([json.loads(q) for f in sys.argv[1:] for q in open(f)]), indent=1))  # fmt: skip
