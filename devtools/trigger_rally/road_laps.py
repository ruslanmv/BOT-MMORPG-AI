"""The teacher learns a practice road lap by lap, like a rally driver with pace notes.

Faster where the last lap went well, slower just before the place where it went wrong.
Only practice roads: the neural driver must later judge new roads on its own.

    python -m devtools.trigger_rally.road_laps TEACHER.json OUT.json LAPS
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .road_drive import drive
from .road_practice import keys, road
from .road_teacher import speeds, teacher


def brake_in_time(want, brake):
    """A wish for speed becomes a plan: start braking early enough (points 2 m apart)."""
    v = want.copy()
    for i in range(len(v) - 2, -1, -1):
        v[i] = min(v[i], (v[i + 1] ** 2 + 4.0 * brake) ** 0.5)
    return v


def learn_road(job):
    key, params, car, laps = job
    rd = road(key)
    grip, brake, top, air, ramp = (params[i] for i in (4, 5, 6, 10, 11))
    want = speeds(rd, grip, 1e4, top, air, ramp)
    n = len(want)
    best = (-9.0, None, None)
    first = None
    for lap in range(laps):
        plan = brake_in_time(want, brake)
        frames = []
        # more time than the limit at first, so that the whole road is seen
        result = drive(rd, teacher(tuple(params), plan), car=car, slack=1.3, frames=frames)
        first = first or result
        if result["score"] > best[0]:
            best = (result["score"], plan, result)
        f = np.array(frames)
        i = f[:, 13].astype(int)
        v = np.hypot(f[:, 5], f[:, 6])
        away = np.hypot(*(rd.route[i] - f[:, :2]).T)
        side = np.abs(f[:, 3] * f[:, 6] - f[:, 4] * f[:, 5]) / np.maximum(v, 3)
        bad = (away > 6) | ((side > 0.45) & (v > 5)) | (f[:, 8] < 0.5)
        bad |= (v < 4) & (np.arange(len(v)) > 60)
        scale = np.ones(n)
        seen = np.zeros(n, bool)
        seen[: i[-1] + 1] = True
        scale[seen] = 1.05 if lap < laps // 2 else 1.025
        starts = np.flatnonzero(bad & ~np.r_[False, bad[:-1]])
        last = -99
        for s in starts:
            if i[s] - last < 15:  # the same trouble
                continue
            last = i[s]
            scale[max(0, i[s] - 28) : i[s] + 4] = 0.86
        want = np.clip(want * scale, 5.0, top)
    return key, best, first


if __name__ == "__main__":
    given = json.loads(open(sys.argv[1]).read())
    params = given["params"] + [30.0] * (12 - len(given["params"]))
    jobs = [(k, params, given["car"], int(sys.argv[3])) for k in keys("practice")]
    with ProcessPoolExecutor() as pool:
        out = list(pool.map(learn_road, jobs))
    print("first lap passed", sum(f["passed"] for _, _, f in out), "of", len(out))
    print("best lap passed", sum(b[2]["passed"] for _, b, _ in out), "of", len(out))
    for key, (_, _, r), _ in out:
        if not r["passed"]:
            print(key, r["finished"], r["reset"], r["done"], r["adjusted_s"], r["limit_s"])
    with open(sys.argv[2], "w") as file:
        json.dump(
            dict(
                given,
                params=params,
                roads={k: dict(plan=b[1].round(2).tolist(), lap=b[2]) for k, b, _ in out},
            ),
            file,
        )
