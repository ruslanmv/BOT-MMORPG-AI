"""Does a goal from the big map still help when she listens to the way eyes? The real explorer in the land with climbing (rocky/climb_land.py). Dev only, no game.

    python devtools/map_goal/goal_and_eyes.py FIRST END [OUT.jsonl] [--work 4]

Every land: 4 minutes of exploring with eyes (80 % found, 10 % false), saved as her map. Then 3 minutes from the same start with that map: once as she is ("eyes"), once with her far targets taken from the
big map ("eyes+goal"). The map teaches itself from her steps, her climbs and what the eyes called closed."""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import types
from multiprocessing import get_context
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "rocky")]
import climb_land as cl  # noqa: E402
import map_goal as mg  # noqa: E402

FIRST_S, THEN_S = 240, 180
WHEN = os.environ.get("GOAL_WHEN", "nowhere")  # or "always"
EYES = (0.8, 0.1, 10.0)
BLIND = (
    os.environ.get("GOAL_EYES") == "none"
)  # without way eyes, as she runs in the game today
AHEAD = 28.0  # the target is the point of the way this far ahead (map pixels)
AGAIN_S = 60.0
SLOW_S, SLOW = (
    60.0,
    8,
)  # "getting nowhere": fewer new squares than this in the last minute (12 a minute is normal here), or a recovery


def picture(w, seed: int):
    """The big map of this land in its own colours: slopes shaded with lines, sea, roads, clouds, names."""
    r = np.random.default_rng(seed + 70_000_000)
    n = w.steep.shape[0]

    def soft(size):
        k = n // size + 3
        return cv2.resize(
            r.random((k, k)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC
        )

    low, top = r.uniform(80, 200, 3), r.uniform(80, 200, 3)
    pic = low + (top - low) * soft(140)[..., None]
    depth = cv2.GaussianBlur(w.steep.astype(np.float32), (0, 0), 2.5)
    pic -= (r.uniform(16, 40) * depth)[..., None]
    pic -= 22 * ((soft(18) * 9 % 1 < 0.16) & (depth > 0.5))[..., None]
    pic[w.water > 0] = r.uniform(60, 200, 3)
    pic += r.normal(0, 5, pic.shape)
    pic *= (0.86 + 0.28 * soft(200))[..., None]
    road = cv2.inRange(w.im, (110, 160, 160), (110, 160, 160))
    pic[cv2.erode(road, np.ones((3, 3), np.uint8)) > 0] = r.uniform(205, 245)
    for q in r.uniform(20, n - 20, (40, 2)):
        cv2.circle(pic, tuple(map(int, q)), 8, (255, 255, 255), -1)
    return pic.clip(0, 255).astype(np.uint8)


class Goals:
    """In the place of explore_live.frontier: the next point of the way to a goal from the map; the old way when the map says it does not know."""

    def __init__(self, w, seed, old, walls, told, when: str = "always"):
        self.when, self.squares, self.log, self.trouble = when, set(), [], -1e9
        self.w, self.old, self.walls, self.told = w, old, walls, told
        self.m = mg.MapGoal(picture(w, seed))
        self.off = w.start + np.random.default_rng(seed + 80_000_000).normal(
            0, 2, 2
        )  # the two maps never lie exactly over each other
        self.way, self.at, self.n, self.lost = [], -1e9, 0, 0
        self.asked = self.given = 0

    def lessons(self, visited) -> None:
        self.m.teach(np.reshape(visited, (-1, 2)) + self.off)
        for p, way in self.walls().walls[self.n :]:
            a = math.radians(way)
            self.m.teach(
                blocked=[p + self.off + 8 * np.array([math.sin(a), -math.cos(a)])]
            )
        self.n = len(self.walls().walls)
        for p in self.told.closed:
            self.m.teach(blocked=[p - self.w.start + self.off])
        self.told.closed = []

    def nowhere(self, visited) -> bool:
        """She found little new ground in the last minute, or came off a rock."""
        first = not self.log
        known = len(self.squares)
        for p in visited if first else visited[-400:]:
            self.squares.add((int(p[0] // 16), int(p[1] // 16)))
        self.log.append((self.w.t, 0 if first else len(self.squares) - known))
        if self.w.t < SLOW_S / 2:
            return False
        return (
            sum(n for t, n in self.log if t > self.w.t - SLOW_S) < SLOW
            or self.w.t - self.trouble < SLOW_S
        )

    def __call__(self, crop, pos, visited, avoid=(), **k):
        if len(self.walls().walls) > self.n:
            self.trouble = self.w.t
        self.lessons(visited)
        nowhere = self.nowhere(visited)
        if self.when == "nowhere" and not self.way and not nowhere:
            return self.old(crop, pos, visited, avoid, **k)
        here = np.asarray(pos, float) + self.off
        if (
            len(avoid) > self.lost or len(avoid) == 12 and self.way
        ):  # the last target was given up
            if self.way:
                self.m.failed(avoid[-1] + self.off)
            self.way = []
        self.lost = len(avoid)
        while self.way and np.hypot(*(self.way[0] - here)) < 15:
            self.way.pop(0)
        if not self.way or self.w.t - self.at > AGAIN_S:
            self.asked += 1
            g = self.m.goal(here)
            self.at = self.w.t
            self.way = [np.array(p) for p in g["way"]] if g["ok"] else []
            self.given += g["ok"]
        if not self.way:
            return self.old(crop, pos, visited, avoid, **k)
        near = [i for i, p in enumerate(self.way) if np.hypot(*(p - here)) <= AHEAD]
        return self.way[near[-1] if near else 0] - self.off


class Told(cl.Told):
    """The eyes, and where they saw something closed: 6 pixels ahead, said at two different looks at least."""

    def __init__(self, *a):
        super().__init__(*a)
        self.closed, self.count = [], {}

    def advice(self, full):
        out = super().advice(full)
        for side, v in out["ways"].items():
            if v["says_closed"]:
                a = math.radians(self.w.cam + side)
                p = self.w.pos + 7 * np.array([math.sin(a), -math.cos(a)])
                key = tuple((p // 8).astype(int))
                self.count[key] = self.count.get(key, 0) + 1
                if self.count[key] == 2:
                    self.closed.append(p)
        return out


def run(seed: int, seconds: float, memory: Path, goal: str) -> dict:
    d, w = cl.explorer("heed+mind+back"), cl.Climb(seed)
    eyes, made = Told(w, *EYES[:2]), []
    real = d.detect.Blocked

    def blocked(*a, **k):
        made.append(real(*a, **k))
        return made[-1]

    cal = types.SimpleNamespace(
        crop=w.crop, boxes=lambda _f: {"health": cl.bench.FULL}, layout=None
    )
    goals = Goals(w, seed, d.ex.frontier, lambda: made[0], eyes, goal) if goal else None
    with tempfile.TemporaryDirectory() as out, mock.patch.object(d.live.healthbar, "find", lambda *_a, **_k: []), mock.patch.object(d.detect, "f_prompt", lambda *_a, **_k: None), \
         mock.patch.object(d.detect, "Blocked", blocked), mock.patch.object(d.ex, "DOUBT", EYES[2]), mock.patch.object(d.ex, "frontier", goals or d.ex.frontier):  # fmt: skip
        a = types.SimpleNamespace(
            memory=str(memory),
            seconds=seconds,
            out=Path(out),
            leave_corners=True,
            paths=True,
            room=1,
            way_eyes=None if BLIND else eyes,
        )
        s = d.run(
            a,
            cal,
            w.send,
            cl.bench.Pictures(w, 0.15),
            clock=lambda: w.t,
            sleep=lambda x: setattr(w, "t", w.t + x),
        )
    return {"minutes": round(w.t / 60, 2), "recoveries": s.get("climbs", 0), "climbs": w.climbs, "new": s.get("new_squares_this_run") or 0, "stopped": s.get("stopped"), "known": s.get("memory") or s.get("known"),
            **({"asked": goals.asked, "given": goals.given} if goal else {})}  # fmt: skip


def one(seed: int) -> list:
    cv2.setNumThreads(1)
    rows = []
    with tempfile.TemporaryDirectory() as t:
        first = run(seed, FIRST_S, Path(t) / "a" / "map", "")
        for name, goal in (("eyes", ""), ("eyes+goal", WHEN)):
            shutil.copytree(Path(t) / "a", Path(t) / name)
            rows.append(
                {"way": name, "land": seed, "first_new": first["new"]}
                | run(seed, THEN_S, Path(t) / name / "map", goal)
            )
    return rows


def table(rows) -> None:
    by = {w: [r for r in rows if r["way"] == w] for w in ("eyes", "eyes+goal")}
    dice = np.random.default_rng(0)
    for w, x in by.items():
        print(
            w,
            json.dumps(
                {
                    "lands": len(x),
                    **{
                        k: round(float(np.mean([r[k] for r in x])), 2)
                        for k in ("new", "recoveries", "climbs", "minutes")
                    },
                    "early": sum(r["minutes"] < THEN_S / 60 - 0.1 for r in x),
                }
            ),
        )
    for k in ("new", "recoveries"):
        d = np.array([b[k] - a[k] for a, b in zip(by["eyes"], by["eyes+goal"])])
        m = dice.choice(d, (10000, len(d))).mean(1)
        print(
            k,
            "difference",
            round(float(d.mean()), 2),
            [round(float(v), 2) for v in np.quantile(m, (0.025, 0.975))],
            "better/worse",
            int((d > 0).sum()),
            int((d < 0).sum()),
        )
    print(
        "goals",
        sum(r["given"] for r in by["eyes+goal"]),
        "of",
        sum(r["asked"] for r in by["eyes+goal"]),
        "asked",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--work", type=int, default=4)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit("played already")
    rows = []
    with get_context("spawn").Pool(a.work) as pool:
        for r in pool.imap(one, range(a.first, a.end)):
            rows += r
            if a.out:
                a.out.parent.mkdir(parents=True, exist_ok=True)
                with a.out.open("a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(x) + "\n" for x in r))
            else:
                print(json.dumps(r), flush=True)
    table(rows)
