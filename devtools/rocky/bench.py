"""Land full of small rocks and ledges that the small map does not show: which memory of rocks loses the least time? Dev only, no game.

    python devtools/rocky/bench.py today,far,patch,back FIRST END [OUT.jsonl]

The real walking explorer (drive_explore.py) for 3 pretend minutes a world. Running against a stone she climbs: slowly, and the skill icons are gone, until "x"
lets go or she is over it. Only the memory of rocks is exchanged; "quick" also exchanges the waiting after "x" (quick.py).
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map"), str(HERE.parent / "pc_control")]  # fmt: skip
import drive_explore  # noqa: E402
import pretend  # noqa: E402
import quick  # noqa: E402
from patches import Patches  # noqa: E402

MEMORY = {
    "today": {},
    "far": {"near_px": 20.0},
    "patch": {"patch": 15.0},
    "back": {"back_px": 10.0},
    "patch+back": {"patch": 15.0, "back_px": 10.0},
    "far30": {"near_px": 30.0},
    "stone": {"patch": 1e9},
    "far+stone": {"near_px": 20.0, "patch": 1e9},
}
SECONDS, SLOW = 180, 0.25
FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)


class Rocky(pretend.World):
    def __init__(self, seed: int):
        super().__init__(seed, rocks=25)
        r = np.random.default_rng(seed + 10_000_000)
        self.stones = []
        patches = int(
            r.uniform(900, 1900)
        )  # set so that today's memory climbs 1 to 6 times a minute, as live
        for _ in range(patches):
            c = r.uniform(140, pretend.SIZE - 140, 2)
            if np.hypot(*(c - self.start)) < 25:
                continue
            if r.random() < 0.65:  # a patch of 3 to 10 stones
                for p in c + r.normal(0, 7, (int(r.integers(3, 11)), 2)):
                    self.stones.append((*p, float(r.uniform(1.2, 3.0))))
            else:  # a ledge
                a, n = r.uniform(0, math.pi), int(r.integers(6, 15))
                for k in range(n):
                    self.stones.append((c[0] + math.cos(a) * k * 2, c[1] + math.sin(a) * k * 2, 1.4))  # fmt: skip
        s = np.array(self.stones)
        self.at, self.wide = s[:, :2], s[:, 2]
        self.climb, self.top, self.foot = False, False, None
        self.climbs, self.climb_s = 0, 0.0
        self.dice, self.falls_till = np.random.default_rng(seed + 20_000_000), 0.0
        self.x_at, self.waits = None, []  # seconds from the first "x" to walking on

    def _stone(self, p) -> bool:
        return bool((np.hypot(*(self.at - p).T) < self.wide).any())

    def walk(self, way: float, dt: float) -> None:
        if self.t < self.falls_till:
            return  # nobody walks in the air
        if self.climb:
            self.climb_s += dt
            p = self.pos + np.array([math.sin(way), -math.cos(way)]) * pretend.SPEED * SLOW * dt  # fmt: skip
            self.pos = p
            if not self._stone(p):  # down again, or over it
                self.climb = False
        else:
            ahead = self.pos + np.array([math.sin(way), -math.cos(way)]) * pretend.SPEED * dt  # fmt: skip
            if self._stone(ahead):
                self.climb, self.foot = True, self.pos.copy()
                self.climbs += 1
                self.pos = ahead
            else:
                super().walk(way, dt)
        self.swim = self.wet(self.pos) or self.climb

    def send(self, what, watch=None, **k):
        r = super().send(what, watch, **k)
        if what == "key" and k.get("name") == "x" and self.climb:
            self.climb, self.pos = False, self.foot.copy()
            # how long she falls is not measured in the game yet: 0.1 to 0.9 seconds
            self.falls_till = self.t + float(self.dice.uniform(0.1, 0.9))
        if what == "key" and k.get("name") == "x" and self.x_at is None:
            self.x_at = self.t
        if what == "drive" and k.get("keys") and self.x_at is not None:
            self.waits.append(self.t - self.x_at)
            self.x_at = None
        return r


class Pictures(pretend.Stream):
    """While she falls the walking screen is not back yet."""

    def latest(self, fresh=True, timeout=3.0):
        w, wet = self.world, self.world.swim
        w.swim = wet or w.t + self.look_s < w.falls_till
        full = super().latest(fresh, timeout)
        w.swim = w.swim if w.climb else w.wet(w.pos)
        return full


def one(job) -> dict:
    name, seed = job
    d = quick.module(name) if name in quick.SETS else drive_explore
    w = Rocky(seed)
    cal = types.SimpleNamespace(crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None)  # fmt: skip
    made = lambda *_a, **_k: Patches(lambda: w.t, **MEMORY.get(name, {}))  # noqa: E731
    with tempfile.TemporaryDirectory() as out, mock.patch.object(d.detect, "Blocked", made):  # fmt: skip
        a = types.SimpleNamespace(memory=None, seconds=SECONDS, out=Path(out))
        s = d.run(a, cal, w.send, Pictures(w, 0.15), clock=lambda: w.t, sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
    m = w.t / 60
    return {"memory": name, "world": seed, "minutes": round(m, 2), "climbs": w.climbs, "climb_s": round(w.climb_s, 1), "squares": s.get("new_squares_this_run"), "wait_s": round(float(np.mean(w.waits)), 2) if w.waits else None, "waits": len(w.waits),
            "stopped": s.get("stopped")}  # fmt: skip


def table(rows) -> dict:
    out = {}
    for name in dict.fromkeys(r["memory"] for r in rows):
        x = [r for r in rows if r["memory"] == name]
        m = sum(r["minutes"] for r in x)
        out[name] = {"worlds": len(x), "climbs_a_minute": round(sum(r["climbs"] for r in x) / m, 2), "squares_a_world": round(sum(r["squares"] or 0 for r in x) / len(x), 1),
                     "wait_s": round(sum((r["wait_s"] or 0) * r["waits"] for r in x) / max(1, sum(r["waits"] for r in x)), 2), "stuck_ends": sum("rocks" in (r["stopped"] or "") for r in x), "other_ends": sum("rocks" not in (r["stopped"] or "") and r["minutes"] < SECONDS / 60 - 0.2 for r in x)}  # fmt: skip
    return out


def main(names: str, first: str, end: str, out: str = "") -> None:
    from multiprocessing import Pool

    if out and Path(out).exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    jobs = [(n, s) for s in range(int(first), int(end)) for n in names.split(",")]
    rows = []
    with Pool(4) as p:
        for r in p.imap_unordered(one, jobs):
            rows.append(r)
            print(json.dumps(r), flush=True)
    rows.sort(key=lambda r: (r["world"], r["memory"]))
    if out:
        Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps(table(rows), indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:]) if len(sys.argv) >= 4 else sys.exit(__doc__)
