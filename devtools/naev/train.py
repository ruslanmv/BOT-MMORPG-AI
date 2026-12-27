"""Practice for the Naev pilot: change the network's numbers a little, let every version duel, move towards the winners.

    python devtools/naev/train.py --out .dev-data/naev/p1 [--gens 200] [--procs 3]

Each generation tries pairs of opposite changes on the same new practice duels (seeds 1000-7999), half from each side. Writes
log.jsonl and net.json (the running mean), and continues from there when started again.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena  # noqa: E402

N = 8 * 9 + 3 * 9


def sided(seed: int, enemy: str, w=None) -> dict:
    """Odd seeds: our pilot is ship A. Even seeds: ship B."""
    d = arena.duel(seed, *(("duelist", enemy) if seed % 2 else (enemy, "duelist")))
    return {**d, "w": w} if w else d


def score(r: dict) -> float:
    us, them = ("a", "b") if r["seed"] % 2 else ("b", "a")
    if r[us + "_won"]:
        return 1 + 0.3 * r[us + "_hp"] / 100
    if r[them + "_won"]:
        return 0.0
    return 0.3 if r["a_left"] == 0 else 0.15  # both down / nobody down


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--enemy", default="empire_norun")
    ap.add_argument("--gens", type=int, default=200)
    ap.add_argument("--pairs", type=int, default=9)
    ap.add_argument("--duels", type=int, default=6)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--sigma", type=float, default=0.06)
    ap.add_argument("--rate", type=float, default=0.12)
    ap.add_argument("--display", type=int, default=60)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / "net.json"
    st = json.loads(f.read_text()) if f.exists() else {"w": [0.0] * N, "m": [0.0] * N, "v": [0.0] * N, "gen": 0}  # fmt: skip
    for gen in range(st["gen"] + 1, a.gens + 1):
        t0, rnd = time.time(), random.Random(gen)
        eps = [[rnd.gauss(0, 1) for _ in range(N)] for _ in range(a.pairs)]
        vers = [[round(w + s * a.sigma * e, 5) for w, e in zip(st["w"], ep)] for ep in eps for s in (1, -1)]  # fmt: skip
        first = 2 * rnd.randint(500, 3990)
        seeds = [first + i for i in range(a.duels)]
        jobs = [(i, s) for i in range(len(vers)) for s in seeds]
        chunks = [jobs[k :: a.procs] for k in range(a.procs)]

        def play(k):
            duels = [sided(s, a.enemy, i + 1) for i, s in chunks[k]]
            return arena.run(duels, f":{a.display + k}", 60, 400, load="vulcan", weights=vers, speed=6, fps=1000)  # fmt: skip

        with ThreadPoolExecutor(a.procs) as ex:
            rows = [r for part in ex.map(play, range(a.procs)) for r in part]
        if len(rows) < 0.9 * len(jobs):
            print(json.dumps({"gen": gen, "error": f"only {len(rows)} of {len(jobs)} duels ended"}), flush=True)  # fmt: skip
            continue
        got: dict = {}
        for r in rows:
            got.setdefault(r["w"] - 1, []).append(score(r))
        fit = [sum(got.get(i, [0])) / max(1, len(got.get(i, [0]))) for i in range(len(vers))]  # fmt: skip
        order = sorted(range(len(fit)), key=lambda i: fit[i])
        rank = [0.0] * len(fit)
        for pos, i in enumerate(order):  # equal scores share their place
            same = [q for q, j in enumerate(order) if fit[j] == fit[i]]
            rank[i] = sum(same) / len(same) / (len(fit) - 1) - 0.5
        g = [sum((rank[2 * p] - rank[2 * p + 1]) * eps[p][j] for p in range(a.pairs)) / a.pairs for j in range(N)]  # fmt: skip
        for j in range(N):  # Adam
            st["m"][j] = 0.9 * st["m"][j] + 0.1 * g[j]
            st["v"][j] = 0.99 * st["v"][j] + 0.01 * g[j] ** 2
            mh, vh = st["m"][j] / (1 - 0.9**gen), st["v"][j] / (1 - 0.99**gen)
            st["w"][j] += a.rate * a.sigma * 3 * mh / (math.sqrt(vh) + 1e-8)
        st["gen"] = gen
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(st))
        tmp.replace(f)
        won = sum(score(r) >= 1 for r in rows) / len(rows)
        line = {"gen": gen, "mean": round(sum(fit) / len(fit), 3), "best": round(max(fit), 3), "won": round(won, 3), "duels": len(rows), "s": round(time.time() - t0)}  # fmt: skip
        with (out / "log.jsonl").open("a") as h:
            h.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)


if __name__ == "__main__":
    main()
