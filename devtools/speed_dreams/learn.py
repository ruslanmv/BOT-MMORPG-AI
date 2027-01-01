"""The Speed Dreams driver learns by practice, as in TORCS: many slightly different drivers race, the best ones shape the next
group (CMA-ES). Every round uses other tracks; the check tracks are only watched (docs/speed-dreams-task.md).

    .venv/bin/python devtools/speed_dreams/learn.py --out .dev-data/speed-dreams/zero --rounds 60
    .venv/bin/python devtools/speed_dreams/learn.py --out .dev-data/speed-dreams/torcs --rounds 60 --init docs/torcs-results/v2/driver-weights.txt
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "torcs"))
sys.path.insert(0, str(HERE))
import sd  # noqa: E402
import tracks  # noqa: E402
from practice import CMA, NPAR, scales, start_net  # noqa: E402 - the one made for TORCS

GEN_TIMES = sd.ROOT / "game-drivers-generated.json"


def game_times(names, workers) -> dict:
    """track -> the three game drivers' times; generated roads are timed once and remembered."""
    have = tracks.times() | (json.loads(GEN_TIMES.read_text()) if GEN_TIMES.exists() else {})
    todo = [(n, d, i) for n in names if n not in have for d, i in tracks.GAME_DRIVERS.items()]
    got = sd.many([lambda b, n=n, d=d, i=i: b.stock(n.split("/")[1], n.split("/")[0], d, i) for n, d, i in todo], workers)
    for (n, d, _), r in zip(todo, got):
        have.setdefault(n, {})[d] = r["time"] if r["why"] == "finished" else None
    if todo:
        GEN_TIMES.write_text(json.dumps({k: v for k, v in have.items() if "/gen-" in k}))
    return {n: have[n] for n in names}


def cost(r, best, laps) -> float:
    """1.0 = as fast as the fastest game driver; not finishing, damage and leaving the road cost extra."""
    full = best * laps / 3
    if r["why"] == "error":
        return 3.0
    t = r["time"] if r["why"] == "finished" else r["time"] + max(0.0, laps * r["length"] - r["dist"]) / 12 + 0.3 * full
    return min(3.0, t / full + r["damage"] * 1e-5 + r["off"] * 0.002)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=60)
    ap.add_argument("--pop", type=int, default=32)
    ap.add_argument("--generated", type=int, default=8, help="generated roads per round")
    ap.add_argument("--real", type=int, default=3, help="the game's own practice tracks per round")
    ap.add_argument("--roads", type=int, default=400, help="how many generated practice roads to use")
    ap.add_argument("--sigma", type=float, default=0.12)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--init", help="start from this weights file; without it the network starts silent")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    part = tracks.split()
    real, check = part["practice"], part["check"]
    gen, more = tracks.generate(range(1, a.roads + 1)), tracks.generate(range(5001, 5025))
    times = game_times(real + check + gen + more, a.workers)
    good = {n for n, t in times.items() if all(t.values())}
    real, check, gen = [n for n in real if n in good], [n for n in check + more if n in good], [n for n in gen if n in good]
    print(len(real), "game tracks and", len(gen), "generated roads for practice,", len(check), "check tracks", flush=True)
    x0 = np.loadtxt(a.init) if a.init else start_net(a.seed)
    assert len(x0) == NPAR
    es, pick = CMA(x0, a.sigma, scales(), a.pop, a.seed), np.random.default_rng(a.seed + 1000)
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="sd-practice-") as tmp, ThreadPoolExecutor(a.workers) as ex, (out / "log.jsonl").open("a") as log:
        free = [sd.Bench(Path(tmp) / str(i)) for i in range(a.workers)]

        def one(job):
            b = free.pop()
            try:
                net, n, laps = job
                return b.ours(n.split("/")[1], n.split("/")[0], net, laps)
            finally:
                free.append(b)

        def race(nets, names, laps):
            jobs = []
            for i, x in enumerate(nets):
                f = Path(tmp) / f"n{i}.txt"
                np.savetxt(f, x, fmt="%.6g")
                jobs += [(f, n, laps) for n in names]
            rs = list(ex.map(one, jobs))
            c = [cost(r, min(times[j[1]].values()), laps) for r, j in zip(rs, jobs)]
            return np.reshape(c, (len(nets), len(names))), rs

        def watch(g):
            np.savetxt(out / f"r{g:03d}.txt", es.m, fmt="%.6g")
            c, rs = race([es.m], check, 3)
            won = [sum(r["time"] < t for t in times[n].values()) >= 2 for r, n in zip(rs, check) if r["why"] == "finished"]
            row = {"round": g, "check": round(float(c.mean()), 4), "beats_2_of_3": sum(won), "of": len(check), "not_finished": sum(r["why"] != "finished" for r in rs),
                   "damage": int(np.mean([r.get("damage", 0) for r in rs])), "s": round(time.time() - t0)}  # fmt: skip
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(row, flush=True)

        watch(0)
        for g in range(1, a.rounds + 1):
            now = [*pick.choice(gen, a.generated, replace=False), *pick.choice(real, a.real, replace=False)]
            c, _ = race(es.ask(), [str(n) for n in now], 2)
            es.tell(c.mean(1))
            log.write(json.dumps({"round": g, "mean": round(float(c.mean()), 4), "best": round(float(c.mean(1).min()), 4), "sigma": round(es.s, 4)}) + "\n")
            if g % 10 == 0 or g == a.rounds:
                watch(g)
    return 0


if __name__ == "__main__":
    sys.exit(main())
