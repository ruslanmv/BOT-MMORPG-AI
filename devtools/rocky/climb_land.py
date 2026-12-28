"""Land where walking into a slope makes her climb, set so that today's explorer climbs as often as it does in the game. Dev only, no game.

    python devtools/rocky/climb_land.py today,plain FIRST END [OUT.jsonl] [--work 3]

``today``: the explorer as it is; ``plain``: without leaving corners along her trail (leave_corners=False). Others: see CHANGES. README.md, "Land with climbing"."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import drive_explore  # noqa: E402
import pretend  # noqa: E402

SECONDS = 90  # as the short live runs
STAMINA = (
    12.0  # seconds she can climb; walking gives it back four times as fast (made up)
)
HIGH = 5.0  # seconds climbed: letting go or falling from there hurts (made up)
MOST = 0.7  # the steepest land has this share of slopes; how much a land has is drawn from 0 to MOST


class Climb(pretend.World):
    def __init__(self, seed: int):
        super().__init__(seed, rocks=8)
        r = np.random.default_rng(seed + 50_000_000)
        n = pretend.SIZE
        h = np.zeros((n, n), np.float32)
        for size, much in ((120, 1.0), (45, 0.8), (16, 0.45)):
            k = n // size + 3
            h += much * cv2.resize(
                r.random((k, k)).astype(np.float32),
                (n, n),
                interpolation=cv2.INTER_CUBIC,
            )
        yy, xx = np.mgrid[:n, :n]
        h[np.hypot(xx - self.start[0], yy - self.start[1]) < 14] = -9
        self.share = float(r.uniform(0, MOST))
        self.steep = h > np.quantile(h, 1 - self.share)
        road = cv2.inRange(self.im, (110, 160, 160), (110, 160, 160))
        self.steep &= road == 0  # roads can be walked
        self.climb, self.foot, self.up = False, None, 0.0
        self.stamina, self.falls_till = STAMINA, 0.0
        self.climbs, self.climb_s, self.falls, self.high_drops = 0, 0.0, 0, 0
        self.places, self.dice = [], np.random.default_rng(seed + 60_000_000)

    def slope(self, p) -> bool:
        return bool(self.steep[int(round(p[1])), int(round(p[0]))])

    def _down(self, fell: bool) -> None:
        self.falls += fell
        self.high_drops += self.up > HIGH
        self.climb, self.pos, self.up = False, self.foot.copy(), 0.0
        self.falls_till = self.t + float(self.dice.uniform(0.3, 1.0))

    def walk(self, way: float, dt: float) -> None:
        if self.t < self.falls_till:
            return
        step = np.array([math.sin(way), -math.cos(way)]) * pretend.SPEED * dt
        if self.climb:
            self.climb_s += dt
            self.up += dt
            self.stamina -= dt
            self.pos = self.pos + step * 0.25
            if self.stamina <= 0:
                self._down(True)
            elif not self.slope(self.pos):  # over the top, or down again
                self.climb, self.up = False, 0.0
        elif (
            self.slope(self.pos + step)
            and (self.pos + step).min() > 120
            and (self.pos + step).max() < pretend.SIZE - 120
        ):
            self.climb, self.foot, self.up = True, self.pos.copy(), 0.0
            self.climbs += 1
            self.places.append((self.t, *self.pos))
            self.pos = self.pos + step
        else:
            self.stamina = min(STAMINA, self.stamina + 4 * dt)
            super().walk(way, dt)
        self.swim = self.wet(self.pos) or self.climb

    def send(self, what, watch=None, **k):
        r = super().send(what, watch, **k)
        if what == "key" and k.get("name") == "x" and self.climb:
            self._down(False)
        return r


def again(places) -> list:
    """Climbs with more than 3 seconds since the last one, and how many of them were within 20 pixels of an earlier one."""
    first = [p for i, p in enumerate(places) if i == 0 or p[0] - places[i - 1][0] > 3]
    return [
        len(first),
        sum(
            any(math.hypot(p[1] - q[1], p[2] - q[2]) < 20 for q in first[:i])
            for i, p in enumerate(first)
        ),
    ]


def burst(places) -> int:
    """The most climbs within 3 minutes at one spot (30 map pixels)."""
    p = np.array(places).reshape(-1, 3)
    return max(
        (
            int(
                (
                    (np.hypot(*(p[:, 1:] - q[1:]).T) < 30)
                    & (np.abs(p[:, 0] - q[0]) < 90)
                ).sum()
            )
            for q in p
        ),
        default=0,
    )


CHANGES: dict = {
    "today": (),
    "plain": (),  # leave_corners=False
    # off the rock the way she came first, then towards a road (rocky/quick.py; live no gain on its own)
    "back": (("out = ex.escape_way(c2, tried) if n < 3 else (tried[0] + 180) % 360", "out = ex.escape_way(c2, tried) if n in (1, 2) else (tried[0] + 180) % 360"),),
    # the goal behind the slope is given up after the first climb, not the second
    "drop": (("if target is not None and (climbs_to_target >= 2 or n == 3):",
              "if target is not None and (climbs_to_target >= 2 or n == 3 or (way is not None and abs((math.degrees(math.atan2(target[0] - pos[0], -(target[1] - pos[1]))) - way + 180) % 360 - 180) <= 70)):"),),
    # out along her own trail after the second climb at one place, not the third
    "two": (("corner, corners = memory.Corner(), getattr", "corner, corners = types_corner(memory), getattr"),
            ("def run(a, cal, send, stream", "def types_corner(memory):\n    c = memory.Corner()\n    c.TIMES, c.WITHIN_S = 2, 40.0\n    return c\n\n\ndef run(a, cal, send, stream")),
    # a climbed slope is remembered as wide as slopes are: from 20 pixels around, 80 degrees to either side
    "wide": (("walls.add(climbed_at, way, bump=True)  # her own", "[walls.add(climbed_at + 9 * np.array([math.cos(math.radians(way)), math.sin(math.radians(way))]) * k, (way + 25 * j) % 360, bump=True) for k in (-1, 0, 1) for j in (-1, 1)]  # her own"),),
    # the same for the trail out: two climbs near each other within a minute
    "long": (("corner, corners = memory.Corner(), getattr", "corner, corners = types_corner(memory), getattr"),
             ("def run(a, cal, send, stream", "def types_corner(memory):\n    c = memory.Corner()\n    c.TIMES, c.WITHIN_S, c.NEAR_PX = 2, 60.0, 20.0\n    return c\n\n\ndef run(a, cal, send, stream")),
    # after a climb the way is chosen for new ground away from the slope: the slope is a wall from 20 pixels around, for the half circle
    "half": (("walls.add(climbed_at, way, bump=True)  # her own", "[walls.add(climbed_at + 9 * np.array([math.cos(math.radians(way)), math.sin(math.radians(way))]) * k, (way + 40 * j) % 360, bump=True) for k in (-2, -1, 0, 1, 2) for j in (-1, 0, 1)]  # her own"),),
}  # fmt: skip
FILE = Path(drive_explore.__file__)


def explorer(name: str):
    text = FILE.read_text(encoding="utf-8")
    for part in name.split("+"):
        for old, new in CHANGES[part]:
            if text.count(old) != 1:
                raise SystemExit(
                    f"drive_explore.py is another version: {old[:70]!r} is there {text.count(old)} times"
                )
            text = text.replace(old, new)
    m = types.ModuleType("drive_explore_changed")
    m.__file__ = str(FILE)
    exec(compile(text, str(FILE), "exec"), m.__dict__)
    return m


def one(job) -> dict:
    cv2.setNumThreads(1)
    name, seed, MOSTv = job
    global MOST
    MOST = MOSTv
    d, w = explorer(name), Climb(seed)
    cal = types.SimpleNamespace(
        crop=w.crop, boxes=lambda _f: {"health": bench.FULL}, layout=None
    )
    # no enemies and no key prompts in this land: looking for them costs most of the computing and changes nothing
    quick = (
        mock.patch.object(d.live.healthbar, "find", lambda *_a, **_k: []),
        mock.patch.object(d.detect, "f_prompt", lambda *_a, **_k: None),
    )
    with tempfile.TemporaryDirectory() as out, quick[0], quick[1]:
        a = types.SimpleNamespace(
            memory=None,
            seconds=SECONDS,
            out=Path(out),
            leave_corners=name != "plain",
            paths=True,
            room=1,
        )
        s = d.run(
            a,
            cal,
            w.send,
            bench.Pictures(w, 0.15),
            clock=lambda: w.t,
            sleep=lambda x: setattr(w, "t", w.t + x),
        )
    return {"way": name, "land": seed, "share": round(w.share, 2), "minutes": round(w.t / 60, 2), "recoveries": s.get("climbs", 0), "climbs": w.climbs, "climb_s": round(w.climb_s, 1),
            "burst": burst(w.places), "again": again(w.places), "falls": w.falls, "high_drops": w.high_drops, "new": s.get("new_squares_this_run") or 0, "stopped": s.get("stopped")}  # fmt: skip


def table(rows) -> dict:
    out = {}
    for name in dict.fromkeys(r["way"] for r in rows):
        x = [r for r in rows if r["way"] == name]
        m = sum(r["minutes"] for r in x)
        rec = np.array([r["recoveries"] / r["minutes"] for r in x])
        out[name] = {"lands": len(x), "minutes": round(m, 1), "recoveries_a_minute": round(sum(r["recoveries"] for r in x) / m, 2), "quarters": [round(float(v), 1) for v in np.quantile(rec, (0.1, 0.25, 0.5, 0.75, 0.9))],
                     "climbs_a_minute": round(sum(r["climbs"] for r in x) / m, 2), "new_a_minute": round(sum(r["new"] for r in x) / m, 2), "on_rock_s_a_minute": round(sum(r["climb_s"] for r in x) / m, 1),
                     "falls": sum(r["falls"] for r in x), "high_drops": sum(r["high_drops"] for r in x), "bursts": sorted((r["burst"] for r in x), reverse=True)[:6], "ended_early": sum(r["minutes"] < SECONDS / 60 - 0.1 for r in x)}  # fmt: skip
    return out


if __name__ == "__main__":
    import argparse
    from multiprocessing import Pool

    ap = argparse.ArgumentParser()
    ap.add_argument("ways")
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--work", type=int, default=3)
    ap.add_argument("--most", type=float, default=MOST)
    o = ap.parse_args()
    if o.out and o.out.exists():
        raise SystemExit(f"{o.out} is already there: the test is played once")
    cv2.setNumThreads(1)
    with Pool(o.work) as pool:
        rows = sorted(
            pool.imap_unordered(
                one,
                [
                    (n, s, o.most)
                    for s in range(o.first, o.end)
                    for n in o.ways.split(",")
                ],
            ),
            key=lambda r: (r["land"], r["way"]),
        )
    if o.out:
        o.out.parent.mkdir(parents=True, exist_ok=True)
        o.out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    else:
        for r in rows[:12]:
            print(json.dumps(r))
    for name, t in table(rows).items():
        print(name, json.dumps(t))
