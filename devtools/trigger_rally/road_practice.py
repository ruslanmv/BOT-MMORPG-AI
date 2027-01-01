"""Automatic practice (cross-entropy method): try variations, keep what drives better.

    python -m devtools.trigger_rally.road_practice teacher CAR OUT.json [GENERATIONS]
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

from .road_drive import Road, drive, line
from .road_teacher import START, teacher
from .roads import load


@lru_cache(None)
def road(key):
    return Road(key, load()[key])


def keys(name, longest=10**9):
    return [k for k, v in load().items() if v["split"] == name and v["target_s"] <= longest]


def _lap(job):
    make, params, car, key = job
    return drive(road(key), make(tuple(params)), car=car)


def practise(pool, make, start, width, roads, car, generations, log, size=32, seed=1, per=24):
    rng = np.random.default_rng(seed)
    mean, std = np.array(start, float), np.array(width, float)
    for g in range(generations):
        batch = list(rng.permutation(roads)[:per])
        half = rng.normal(size=(size // 2, len(mean))) * std
        tries = np.vstack([mean, mean + half, mean - half])
        jobs = [(make, t, car, k) for t in tries for k in batch]
        laps = list(pool.map(_lap, jobs, chunksize=8))
        score = np.array([r["score"] for r in laps]).reshape(len(tries), -1).mean(1)
        best = tries[np.argsort(-score)[: size // 4]]
        now = line(laps[: len(batch)])
        mean, std = best.mean(0), 0.7 * best.std(0) + 0.3 * std * 0.9
        log(g, round(float(score[0]), 3), round(float(score.max()), 3), now, mean)
    return mean


if __name__ == "__main__":
    what, car, out = sys.argv[1:4]
    begin = time.time()
    with ProcessPoolExecutor() as pool:

        def log(g, now, best, text, mean):
            print(g, now, best, text, f"{time.time() - begin:.0f} s", flush=True)
            Path(out).write_text(json.dumps(dict(car=car, params=list(map(float, mean)))))

        start = np.array(START)
        found = practise(
            pool, teacher, start, 0.25 * np.abs(start) + 0.05, keys("practice", 430), car,
            int((sys.argv[4:] or [12])[0]), log,
        )
        for name in ("practice", "check"):
            laps = list(pool.map(_lap, [(teacher, found, car, k) for k in keys(name)]))
            print(name, line(laps))
            print([(r["road"], r["done"], r["reset"], r["adjusted_s"], r["limit_s"]) for r in laps if not r["passed"]])
        print(found.round(3).tolist())
