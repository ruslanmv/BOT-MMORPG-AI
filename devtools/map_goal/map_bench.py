"""Made-up lands with mountains, sea and roads, each drawn in its own colours: does a goal from the map help her to see more? (README.md; dev only)

python devtools/map_goal/map_bench.py --lands 1-20 [--work 3] [--out result.json]"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_goal as mg  # noqa: E402

SIDE, SPEED, STUCK_S = 960, 2.0, 5.0
WAYS = ("goal", "today", "straight")
DIRS = [k * math.pi / 4 for k in range(8)]


def noise(r, size):
    n = SIDE // size + 3
    return cv2.resize(
        r.random((n, n)).astype(np.float32), (SIDE, SIDE), interpolation=cv2.INTER_CUBIC
    )


class Land:
    def __init__(self, seed):
        r = self.r = np.random.default_rng(seed)
        h = noise(r, 300) + 0.6 * noise(r, 120) + 0.2 * noise(r, 45)
        h = (h - h.min()) / np.ptp(h)
        gy, gx = np.gradient(cv2.GaussianBlur(h, (0, 0), 4))
        slope = np.hypot(gx, gy)
        sea = h < np.quantile(h, r.uniform(0.08, 0.3))
        steep = slope > np.quantile(slope, r.uniform(0.62, 0.78))
        self.ok = ~(sea | steep)
        road = np.zeros((SIDE, SIDE), np.uint8)
        for _ in range(
            9
        ):  # roads wind through the open land; now and then one crosses a pass
            p, way = r.uniform(80, SIDE - 80, 2), r.uniform(0, 6.28)
            for _ in range(160):
                q = max((p + 7 * np.array([math.cos(way + a), math.sin(way + a)]) for a in (0, 0.35, -0.35, 0.8, -0.8)),
                        key=lambda q: self.free(q) - 0.1 * abs(math.atan2(q[1] - p[1], q[0] - p[0]) - way) if (0 < q).all() and (q < SIDE).all() else -9)  # fmt: skip
                if (
                    not ((0 < q).all() and (q < SIDE).all())
                    or sea[int(q[1]), int(q[0])]
                ):
                    break
                cv2.line(road, tuple(map(int, p)), tuple(map(int, q)), 1, 5)
                way, p = math.atan2(q[1] - p[1], q[0] - p[0]) + r.normal(0, 0.12), q
        self.ok |= road > 0
        self.sea = sea
        low, top, water, line = (
            r.uniform(70, 200, 3),
            r.uniform(70, 200, 3),
            r.uniform(60, 200, 3),
            r.uniform(200, 245),
        )
        pic = low + (top - low) * h[..., None]
        shade = (gx * math.cos(1) + gy * math.sin(1)) / slope.std()
        pic = (
            pic
            + (18 * shade)[..., None]
            - (
                r.uniform(12, 35) * np.clip(slope / np.quantile(slope, 0.7) - 0.6, 0, 1)
            )[..., None]
        )
        pic = np.where(
            ((h * 40) % 1 < 0.12)[..., None]
            & (slope > np.quantile(slope, 0.5))[..., None],
            pic - 22,
            pic,
        )
        pic[sea] = water
        pic = pic + r.normal(0, 5, pic.shape)
        pic = (
            pic * (0.86 + 0.28 * cv2.GaussianBlur(noise(r, 200), (0, 0), 30))[..., None]
        )  # clouds
        pic[cv2.erode(road, np.ones((3, 3), np.uint8)) > 0] = line
        for q in r.uniform(20, SIDE - 20, (25, 2)):
            cv2.circle(pic, tuple(map(int, q)), 8, (255, 255, 255), -1)
        self.pic = pic.clip(0, 255).astype(np.uint8)
        while not self.free(p := r.uniform(300, 660, 2)):
            pass
        self.begin = p

    def free(self, p) -> bool:
        return bool(
            (p > 8).all() and (p < SIDE - 8).all() and self.ok[int(p[1]), int(p[0])]
        )


class Walk:
    """She walks one second at a time. A wall costs time, as in the game; water is seen before she steps into it."""

    def __init__(self, land, seed):
        self.l, self.r, self.pos, self.t = (
            land,
            np.random.default_rng(seed),
            land.begin.copy(),
            0.0,
        )
        self.cells, self.walls, self.lost_s, self.trail, self.bad = (
            set(),
            [],
            0.0,
            [land.begin.copy()],
            {},
        )
        self.way = 0.0

    def cell(self, p):
        return int(p[0] // 8), int(p[1] // 8)

    def step(self, way) -> bool:
        for off in (0, 0.6, -0.6):
            a = way + off + self.r.normal(0, 0.08)
            q = self.pos + SPEED * np.array([math.cos(a), math.sin(a)])
            if self.l.free(q):
                self.pos, self.t = q, self.t + 1
                self.cells.add(self.cell(q))
                self.trail.append(q.copy())
                return True
        self.t += STUCK_S
        self.lost_s += STUCK_S
        self.walls.append(self.pos + 9 * np.array([math.cos(way), math.sin(way)]))
        self.bad[self.cell(self.pos // 3), round(way / (math.pi / 4)) % 8] = self.t
        return False

    def today(self) -> float:
        """The freest of eight ways: most unwalked squares ahead, no water, not the one she was just stopped in."""

        def worth(a):
            v = np.array([math.cos(a), math.sin(a)])
            ahead = [self.pos + k * v for k in range(8, 65, 8)]
            if any(
                (p < 0).any() or (p >= SIDE).any() or self.l.sea[int(p[1]), int(p[0])]
                for p in ahead[:4]
            ):
                return -9
            if (
                self.t
                - self.bad.get(
                    (self.cell(self.pos // 3), round(a / (math.pi / 4)) % 8), -999
                )
                < 90
            ):
                return -5
            return (
                sum(self.cell(p) not in self.cells for p in ahead)
                - 0.4 * abs((a - self.way + math.pi) % (2 * math.pi) - math.pi)
                + self.r.normal(0, 0.3)
            )

        self.way = max(DIRS, key=worth)
        return self.way

    def explore(self, seconds) -> None:
        end = self.t + seconds
        while self.t < end:
            a, n = self.today(), 0
            while n < 12 and self.t < end and self.step(a):
                n += 1


def play(args) -> dict:
    seed, way = args
    land = Land(seed)
    w = Walk(land, seed + 10**6)
    w.explore(480)  # what she knows when the goals begin
    known, lost = len(w.cells), w.lost_s
    end, r = w.t + 600, {"asked": 0, "given": 0, "reached": 0}
    if way == "today":
        w.explore(600)
    dice, m, taught = np.random.default_rng(seed + 5), mg.MapGoal(land.pic), 0
    shift = dice.normal(0, 2, 2)  # the two maps never lie exactly over each other
    while w.t < end and way != "today":
        if way == "goal":
            m.teach(
                np.reshape(w.trail[taught:], (-1, 2)) + shift,
                np.reshape(w.walls, (-1, 2)) + shift,
            )
            taught = len(w.trail)
            g = m.goal(w.pos + shift)
            r["asked"] += 1
            w.t += 1  # to look and to think
            if not g["ok"]:
                w.explore(30)
                continue
            route = [np.array(p) - shift for p in g["way"]]
        else:  # the nearest large unwalked piece, without looking at the map's colours
            seen = np.zeros((SIDE // 8,) * 2, np.float32)
            for x, y in w.cells:
                seen[y, x] = 1
            free = cv2.boxFilter(1 - seen, -1, (11, 11), normalize=False) >= 100
            y, x = np.nonzero(free[6:-6, 6:-6])
            d = np.hypot((x + 6) * 8 - w.pos[0], (y + 6) * 8 - w.pos[1])
            d[d < 50] += 9999
            k = int(
                np.argmin(
                    np.where(
                        [(int(a) + 6, int(b) + 6) in w.bad for a, b in zip(x, y)],
                        np.inf,
                        d,
                    )
                )
            )
            route, gx = (
                [np.array([(x[k] + 6.5) * 8, (y[k] + 6.5) * 8])],
                (int(x[k]) + 6, int(y[k]) + 6),
            )
        r["given"] += 1
        w.t += 1
        fails = 0
        while route and w.t < end:
            q = route[min(2, len(route) - 1)]
            hit = next(
                (
                    k
                    for k in (2, 1, 0)
                    if k < len(route) and np.hypot(*(route[k] - w.pos)) < 7
                ),
                None,
            )
            if hit is not None:
                route, fails = route[hit + 1 :], 0
                continue
            if not w.step(math.atan2(q[1] - w.pos[1], q[0] - w.pos[0])):
                fails += 1
                if fails >= 2:
                    if way == "goal":
                        m.failed(q + shift)
                    else:
                        w.bad[gx] = w.t
                        w.explore(20)
                    break
        r["reached"] += not route
    return {
        "land": seed,
        "way": way,
        "new": len(w.cells) - known,
        "lost_s": w.lost_s - lost,
        **r,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lands", required=True)
    ap.add_argument("--work", type=int, default=3)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit("played already")
    lo, hi = map(int, a.lands.split("-"))
    with ProcessPoolExecutor(a.work) as pool:
        rows = list(pool.map(play, [(s, w) for s in range(lo, hi + 1) for w in WAYS]))
    by = {w: [r for r in rows if r["way"] == w] for w in WAYS}
    gain = np.array([g["new"] - t["new"] for g, t in zip(by["goal"], by["today"])])
    boot = np.random.default_rng(0).choice(gain, (4000, len(gain))).mean(1)
    G = by["goal"]
    out = {"lands": a.lands, "new": {w: round(float(np.mean([r["new"] for r in v])), 1) for w, v in by.items()}, "stuck_s": {w: round(float(np.mean([r["lost_s"] for r in v])), 1) for w, v in by.items()},
           "more_than_today": [round(float(v), 1) for v in (gain.mean(), *np.quantile(boot, (0.025, 0.975)))], "goals": sum(r["given"] for r in G), "reached": round(sum(r["reached"] for r in G) / max(1, sum(r["given"] for r in G)), 3),
           "dont_know": round(1 - sum(r["given"] for r in G) / max(1, sum(r["asked"] for r in G)), 3), "lands_worse": int((gain < 0).sum())}  # fmt: skip
    rules = {"stuck at most 0.6 of today": out["stuck_s"]["goal"] <= 0.6 * out["stuck_s"]["today"], "new ground at least 0.95 of today": out["new"]["goal"] >= 0.95 * out["new"]["today"]}  # fmt: skip
    out |= {"rules": rules, "PASS": all(rules.values())}
    print(json.dumps(out))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(
            json.dumps({"sum": out, "rows": rows}, indent=0) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
