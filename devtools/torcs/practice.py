"""The TORCS driver learns by practice: many slightly different drivers race the practice tracks, the best ones shape the
next group (CMA-ES). Every round uses other tracks, most of them generated (tracks.py); the check tracks are only
watched (docs/torcs-task.md).

    .venv/bin/python devtools/torcs/practice.py --out .dev-data/games/torcs/v1 --generations 150
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torcs as T
import tracks

NIN, NHID, NOUT, NGLOB = 33, 16, 3, 12
NPAR = NGLOB + (NIN + 1) * NHID + (NHID + 1) * NOUT
GEN_REF = T.GAME / "stock-generated.jsonl"
REF = T.HERE.parents[1] / "docs" / "torcs-results" / "stock-practice-check.jsonl"


def start_net(seed=0):
    """Random eyes, silent hands: the output weights are zero, so this drives exactly like the network with all zeros."""
    x = np.zeros(NPAR)
    r = np.random.default_rng(seed)
    x[NGLOB : NGLOB + (NIN + 1) * NHID] = r.normal(0, 0.6, (NIN + 1) * NHID)
    return x


def scales():
    s = np.full(NPAR, 1.0)
    s[:NGLOB] = 0.6
    return s


def ref_times():
    """Track -> inferno's time, for the tracks that bt, berniw and inferno can all finish."""
    return {t: d["inferno"] for t, d in stock_times().items() if all(d.get(k) for k in ("bt", "berniw", "inferno"))}  # fmt: skip


def stock_times() -> dict:
    """Track -> driver -> time over 3 laps (None: did not finish), from the saved timings."""
    got: dict = {}
    for f in (REF, GEN_REF):
        for line in f.read_text().splitlines() if f.exists() else []:
            r = json.loads(line)
            got.setdefault(r["track"], {})[r["driver"]] = r["time"] if r["why"] == "finished" else None  # fmt: skip
    return got


def make_tracks(seeds, workers=4) -> None:
    """Write the generated tracks and time the game's own drivers on them (kept in GEN_REF, so it is done once)."""
    have = stock_times()
    for s in seeds:
        tracks.write(s, T.GEN)
    todo = [f"gen-{s}" for s in seeds if f"gen-{s}" not in have]
    jobs = [lambda b, t=t, d=d: b.stock(t, d) for t in todo for d in sorted(T.STOCK)]
    rs = T.many(jobs, workers) if jobs else []
    with GEN_REF.open("a") as f:
        f.writelines(json.dumps(r) + "\n" for r in rs)


def cost(r, ref, laps):
    """1.0 = as fast as the fastest built-in driver; crashes, damage and leaving the road cost extra."""
    full = ref * laps / 3
    if r["why"] == "error":
        return 10.0
    if r["why"] == "finished":
        t = r["time"]
    else:
        left = max(0.0, laps * r["length"] - r["dist"])
        t = r["time"] + left / 12.0 + 0.3 * full
    return t / full + r["damage"] * 1e-4 + r["off"] * 0.01


def beaten(r, stock) -> int:
    """How many of the four built-in drivers this race was faster than."""
    if r["why"] != "finished":
        return 0
    return sum(t is None or r["time"] < t for t in stock[r["track"]].values())


class CMA:
    def __init__(self, x0, sigma, scale, pop, seed):
        n = len(x0)
        self.n, self.m, self.s, self.D0, self.pop = n, x0.copy(), sigma, scale, pop
        mu = pop // 2
        w = math.log(mu + 0.5) - np.log(np.arange(1, mu + 1))
        self.w = w / w.sum()
        self.mueff = 1 / (self.w**2).sum()
        me = self.mueff
        self.cs = (me + 2) / (n + me + 5)
        self.ds = 1 + 2 * max(0, math.sqrt((me - 1) / (n + 1)) - 1) + self.cs
        self.cc = (4 + me / n) / (n + 4 + 2 * me / n)
        self.c1 = 2 / ((n + 1.3) ** 2 + me)
        self.cmu = min(1 - self.c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me))
        self.ps, self.pc, self.C = np.zeros(n), np.zeros(n), np.eye(n)
        self.chi = math.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
        self.B, self.D, self.g = np.eye(n), np.ones(n), 0
        self.r = np.random.default_rng(seed)

    def ask(self):
        self.Y = (self.r.normal(size=(self.pop, self.n)) * self.D) @ self.B.T
        return self.m + self.s * self.Y * self.D0

    def tell(self, f):
        o = np.argsort(f)[: len(self.w)]
        Y = self.Y[o]
        y = self.w @ Y
        self.m = self.m + self.s * y * self.D0
        self.ps = (1 - self.cs) * self.ps + math.sqrt(self.cs * (2 - self.cs) * self.mueff) * (self.B @ ((self.B.T @ y) / self.D))  # fmt: skip
        self.g += 1
        norm = np.linalg.norm(self.ps)
        hs = norm / math.sqrt(1 - (1 - self.cs) ** (2 * self.g)) < (1.4 + 2 / (self.n + 1)) * self.chi  # fmt: skip
        self.pc = (1 - self.cc) * self.pc + hs * math.sqrt(self.cc * (2 - self.cc) * self.mueff) * y  # fmt: skip
        self.C = (1 - self.c1 - self.cmu) * self.C + self.c1 * np.outer(self.pc, self.pc) + self.cmu * (Y.T * self.w) @ Y  # fmt: skip
        self.s *= math.exp(min(1, (self.cs / self.ds) * (norm / self.chi - 1)))
        if self.g % 5 == 0:
            d, self.B = np.linalg.eigh((self.C + self.C.T) / 2)
            self.D = np.sqrt(np.maximum(d, 1e-12))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--generations", type=int, default=150)
    ap.add_argument("--pop", type=int, default=40)
    ap.add_argument("--sigma", type=float, default=0.12)
    ap.add_argument("--laps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--generated", type=int, default=10, help="generated tracks per round, new ones every round")  # fmt: skip
    ap.add_argument("--real", type=int, default=4, help="the game's own practice tracks per round")  # fmt: skip
    ap.add_argument("--strict", type=float, default=0, help="extra cost for every track slower than inferno")  # fmt: skip
    ap.add_argument("--hard", type=int, default=0, help="per round this many of the 60 tracks that go worst now, and a cost for being slower than before practice")  # fmt: skip
    ap.add_argument("--init", help="start from this weights file")
    ap.add_argument("--save-every", type=int, default=10)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    make_tracks(range(1, 401))
    make_tracks(range(5001, 5025))
    ref, stock = ref_times(), stock_times()
    real = T.SPLIT["practice"] + T.SPLIT["check"]
    gen = [t for t in (f"gen-{s}" for s in range(1, 401)) if t in ref]
    check = [t for t in (f"gen-{s}" for s in range(5001, 5025)) if t in ref]
    print(len(gen), "generated practice tracks,", len(check), "check tracks", flush=True)  # fmt: skip
    pick = np.random.default_rng(a.seed + 1000)
    x0 = np.loadtxt(a.init) if a.init else start_net(a.seed)
    es = CMA(x0, a.sigma, scales(), a.pop, a.seed)
    root = Path(tempfile.mkdtemp(prefix="torcs-practice-"))
    free = [T.Bench(root / str(i)) for i in range(a.workers)]

    def one(job):
        b = free.pop()
        try:
            net, t, laps = job
            return b.ours(t, net, laps)
        finally:
            free.append(b)

    km = 0.0
    t0 = time.time()
    try:
        with ThreadPoolExecutor(a.workers) as ex, (out / "log.jsonl").open("a") as log:

            def race(xs, trs, laps):
                nonlocal km
                jobs = []
                for i, x in enumerate(xs):
                    f = root / f"n{i}.txt"
                    np.savetxt(f, x, fmt="%.6g")
                    jobs += [(f, t, 1 if t == "spring" and laps < 3 else laps) for t in trs]  # fmt: skip
                rs = list(ex.map(one, jobs))
                km += sum(r.get("dist", 0) for r in rs) / 1000
                c = np.array([cost(r, ref[r["track"]], j[2]) for r, j in zip(rs, jobs)]).reshape(len(xs), len(trs))  # fmt: skip
                return c, rs

            zero: dict = {}
            worst: list = []

            def risk(rs, c):
                """The part of the cost that follows the rule: never slower than before practice, no accidents."""
                z = np.array([zero[r["track"]] for r in rs]).reshape(c.shape)
                t = np.array([r["time"] if r["why"] == "finished" else 1e4 for r in rs]).reshape(c.shape)  # fmt: skip
                bad = np.clip(
                    (t / z - 0.98) / 0.02, 0, 1
                )  # 0: at least 2% faster, 1: not faster
                return np.minimum(c, 1.5) + 0.3 * bad

            if a.hard:
                _, rs = race([np.zeros(NPAR)], gen + real, a.laps)
                zero = {r["track"]: r["time"] if r["why"] == "finished" else 1e4 for r in rs}  # fmt: skip
            for g in range(1, a.generations + 1):
                if a.hard and g % 8 == 1:
                    c, rs = race([es.m], gen + real, a.laps)
                    q = risk(rs, c)[0]
                    worst = [rs[i]["track"] for i in np.argsort(-q)[:60]]
                    slow = sum(r["why"] != "finished" or r["time"] >= zero[r["track"]] for r in rs)  # fmt: skip
                    print(g, "all practice tracks:", len(rs), "not faster than before practice:", slow, "cost", round(float(q.mean()), 4), flush=True)  # fmt: skip
                now = [*pick.choice(worst, a.hard, replace=False)] if a.hard else []
                now += [*pick.choice(gen, a.generated, replace=False), *pick.choice(real, a.real, replace=False)]  # fmt: skip
                now = list(dict.fromkeys(str(t) for t in now))
                c, rs = race(es.ask(), now, a.laps)
                if a.hard:
                    c = risk(rs, c)
                f = (c + a.strict * np.maximum(0, c - 1)).mean(1)
                es.tell(f)
                row = {"gen": g, "best": round(float(f.min()), 4), "mean": round(float(f.mean()), 4), "sigma": round(es.s, 4)}  # fmt: skip
                if g % a.save_every == 0 or g == 1 or g == a.generations:
                    np.savetxt(out / f"g{g:04d}.txt", es.m, fmt="%.6g")
                    cp, rp = race([es.m], real, 3)
                    cc, rc = race([es.m], check, 3)
                    row |= {"net_real": round(float(cp.mean()), 4), "net_check": round(float(cc.mean()), 4),
                            "real_beats_3": sum(beaten(r, stock) >= 3 for r in rp), "check_beats_3": sum(beaten(r, stock) >= 3 for r in rc), "of": [len(rp), len(rc)],
                            "accidents": sum(r["why"] != "finished" or r.get("damage", 0) > 300 for r in rp + rc)}  # fmt: skip
                row |= {"km": round(km), "s": round(time.time() - t0)}
                log.write(json.dumps(row) + "\n")
                log.flush()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
