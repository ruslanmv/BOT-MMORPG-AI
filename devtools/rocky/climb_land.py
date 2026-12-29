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
MOST = 0.85  # the steepest land has this share of slopes; how much a land has is drawn from 0 to MOST


class Climb(pretend.World):
    def __init__(self, seed: int):
        super().__init__(seed, rocks=8)
        self.seed = seed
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
        self.share = float(r.uniform(0, MOST))
        self.steep = h > np.quantile(h, 1 - self.share)
        road = cv2.inRange(self.im, (110, 160, 160), (110, 160, 160))
        self.steep &= road == 0  # roads can be walked
        # she starts on the largest connected ground, at the place nearest to the middle with a little room (a closed hole has no way out for anybody)
        free = (~self.steep & (self.water == 0)).astype(np.uint8)
        free[:130] = free[-130:] = 0
        free[:, :130] = free[:, -130:] = 0
        _, lab, stat, _ = cv2.connectedComponentsWithStats(free)
        big = (lab == 1 + int(stat[1:, 4].argmax())).astype(np.uint8)
        ys, xs = np.nonzero(cv2.distanceTransform(big, cv2.DIST_L2, 5) >= 6)
        for k in np.argsort(np.hypot(xs - n / 2, ys - n / 2)):
            p = np.array([xs[k], ys[k]], float)
            if self.free(p):
                break
        self.pos, self.start = p.copy(), p.copy()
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


ALONG = """                climb_times.append(now)
                if way is not None:
                    if now - hug['last'] > 20.0 or not hug['turn']:
                        aim_at = 90.0 if target is None else (math.degrees(math.atan2(target[0] - pos[0], -(target[1] - pos[1]))) - way + 180) % 360 - 180
                        hug['turn'] = 1 if aim_at >= 0 else -1
                    hug.update(way=round((way + 90 * hug['turn']) / 45) * 45 % 360, till=clock() - t_start + 6.0, last=clock() - t_start)
"""
# standing still she turns the camera once round, 45 degrees at a time, and asks the eyes about the way straight ahead only (the part of their check that passed)
LOOK_ROUND = """def look_round(eyes, send, sleep, stream, cal, view, compass, seen, pos, turns=(0, 45, 45, 45, 45, 45, 45, 45)):
    send("drive", keys=[], seconds=0.1)
    for turn in turns:
        if turn:
            send("mouse", dx=round(turn * COUNTS_PER_DEGREE), dy=0, why="explore: look which ways are open")
            view.turned(turn)
            sleep(0.3)
        full = stream.latest()
        cam = (view.see(ex.heading_scores(cal.crop(full))) + compass.fix()) % 360
        said = eyes.advice(full)
        if said and 0 in said["ways"]:
            seen.append((pos.copy(), cam, bool(said["ways"][0]["says_closed"])))


def knows(seen, pos, way):
    return any(np.hypot(*(p - pos)) <= 6 and abs((w - way + 180) % 360 - 180) <= 23 for p, w, _ in seen[-600:])


def looked(seen, pos):
    # how many of the eight ways are known at this place, open or closed
    near = [w for p, w, _ in seen[-600:] if np.hypot(*(p - pos)) <= 6]
    return sum(any(abs((w - x + 180) % 360 - 180) <= 23 for w in near) for x in ex.WAYS)


def run(a, cal, send, stream"""
CHANGES: dict = {
    "today": (),
    # she listens to the eyes everywhere, also where they call everything closed (outdoor_map/eyes_guard.py switched off)
    "noguard": (("getattr(a, \"eyes_guard\", True)", "False"),),
    # the guard believes her trail sooner; and with more, shorter pieces of trail
    "sooner": (("    heed = eyes_guard.Guard()", "    eyes_guard.FEWEST, eyes_guard.WRONG = 2, 0.30\n    heed = eyes_guard.Guard()"),),
    "shorter": (("    heed = eyes_guard.Guard()", "    eyes_guard.FEWEST, eyes_guard.WRONG, eyes_guard.AHEAD = 2, 0.30, (3.0, 6.0)\n    heed = eyes_guard.Guard()"),),
    # after every rock: look round before walking on
    "look": (
        ("def run(a, cal, send, stream", LOOK_ROUND),
        (
            "                climb_times.append(now)\n",
            "                climb_times.append(now)\n                if trust_eyes:\n                    look_round(eyes, send, sleep, stream, cal, view, compass, seen_ways, pos)\n",
        ),
    ),
    # when the eyes warn: only a short look 45 degrees left and right, if one of the two is not known at this place
    "glance": (
        (
            "            force = force or seen_one or wet or warned\n",
            "            if warned and not all(knows(seen_ways, pos, cam_now(read, compass) + d) for d in (-45, 45)):\n                look_round(eyes, send, sleep, stream, cal, view, compass, seen_ways, pos, (45, -90))\n                way = keys = anchor = None\n                walk.reset()\n                continue\n"
            "            force = force or seen_one or wet or warned\n",
        ),
        ("def run(a, cal, send, stream", LOOK_ROUND),
    ),
    # and also when the eyes warn at a place where fewer than five ways are known
    "scan": (
        (
            "            force = force or seen_one or wet or warned\n",
            "            if warned and looked(seen_ways, pos) < 5:\n                look_round(eyes, send, sleep, stream, cal, view, compass, seen_ways, pos)\n                way = keys = anchor = None\n                walk.reset()\n                continue\n"
            "            force = force or seen_one or wet or warned\n",
        ),
    ),
    # the way through the small map of what is around her (local_map/local_map.py) in the place of the best of eight ways, whenever she has a target
    "plan": (
        (
            "def run(a, cal, send, stream",
            "sys.path.append(str(Path(__file__).resolve().parents[1] / 'local_map'))\nimport local_map as lm\n\n\ndef run(a, cal, send, stream",
        ),
        (
            "    seen_ways = []\n",
            "    seen_ways = []\n    around = lm.LocalMap()\n",
        ),
        (
            "                exact = marker.way if marker and marker.active else None\n",
            "                planned = None if s.enemies else around.way(pos, target, visited, walls.walls, seen_ways, lm.on_small_map(ex.colours(crop)[1], pos), kept)\n"
            "                way = way if planned is None else planned\n"
            "                exact = marker.way if marker and marker.active else None\n",
        ),
        ("                if exact is None and (on_round or paths and road[\"on\"]):\n", "                if planned is None and exact is None and (on_round or paths and road[\"on\"]):\n"),
    ),
    # a stall counts at its place only (the wall stays in detect.Blocked), not for the compass way of the whole run: BOT's #486 does this on drawn routes
    "place": (
        (
            "            if seen[\"stuck\"] and way is not None:\n                side =",
            "            stuck.clear()\n            if seen[\"stuck\"] and way is not None:\n                side =",
        ),
    ),
    "plain": (),  # leave_corners=False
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
    # along the slope, always round the same side, until 20 seconds pass without a climb (what a person does at a wall)
    "along": (("climb_times = memory.WayOut(), 0, []\n", "climb_times = memory.WayOut(), 0, []\n    hug = {'turn': 0, 'way': None, 'till': -1.0, 'last': -99.0}\n"),
              ("                climb_times.append(now)\n", ALONG),
              ("                if way is None or force or best[1] != way:\n                    way = best[1]\n",
               "                if now < hug['till'] and ex.look_ahead(crop, hug['way'])[1] <= 0.2:\n                    best = (best[0], hug['way'], *best[2:])\n                if way is None or force or best[1] != way:\n                    way = best[1]\n")),
    # "back", "heed" and "mind" (the climbing repair) are in drive_explore.py since #483 and no longer here
}  # fmt: skip
FILE = Path(drive_explore.__file__)
# "eyes" that are told the truth about the land, or part of it: (finds this share of the slopes, calls this share of the open ways closed, how much a closed way costs)
EYES = {
    "see80x10": (0.8, 0.1, 10.0),
    "see80x5": (0.8, 0.1, 5.0),
    "ahead60x10": (0.6, 0.1, 10.0),
    "ahead80f30x10": (0.8, 0.3, 10.0),
    "ahead60f30x10": (0.6, 0.3, 10.0),
    "ahead80x10hill": (0.8, 0.1, 10.0),
    "see40x10": (0.4, 0.1, 10.0),
    "see60x10": (0.6, 0.1, 10.0),
    "see90x10": (0.9, 0.1, 10.0),
    "see100x10": (1.0, 0.0, 10.0),
    # wrong for whole pieces of land (40 map pixels, all ways) and not by chance at every spot: real eyes err like that
    "see80x10hill": (0.8, 0.1, 10.0),
    "see60x10hill": (0.6, 0.1, 10.0),
    "ahead80x10": (
        0.8,
        0.1,
        10.0,
    ),  # the same eyes, but only what they say about the way straight ahead reaches her
    "see80f30x10": (0.8, 0.3, 10.0),
    "see80f50x10hill": (0.8, 0.5, 10.0),  # half of the good land looks closed, as live on 2026-12-28
    "see": (1.0, 0.0, 1.0),
    "see5": (1.0, 0.0, 5.0),
    "see80": (0.8, 0.1, 5.0),
    "see60": (0.6, 0.1, 5.0),
    "see80f30": (0.8, 0.3, 5.0),
    "see80f50": (0.8, 0.5, 5.0),
}
SEES = 8.0  # map pixels ahead, about 4 seconds of walking


class Told:
    """In the place of way_eyes: says of the way the camera looks and 45 degrees to either side whether a slope is near. One opinion for one place and way."""

    checked = True

    def __init__(self, world, finds, false, sides=(-45, 0, 45), hill=False):
        self.sides, self.hill = sides, hill
        self.w, self.finds, self.false, self.said = world, finds, false, {}
        self.dice = np.random.default_rng(
            world.seed + 1 if hill else 1
        )  # few draws a land with whole hillsides: each land its own

    def advice(self, _full):
        out = {}
        for side in self.sides:
            way = (self.w.cam + side) % 360
            v = np.array([math.sin(math.radians(way)), -math.cos(math.radians(way))])
            near = any(
                self.w.slope(self.w.pos + v * k) for k in np.arange(1, SEES + 0.1)
            )
            key = (*(self.w.pos // 6).astype(int), round(way / 45) % 8, near)
            if self.hill:
                key = (*((self.w.pos + v * SEES / 2) // 40).astype(int), near)
            if key not in self.said:
                self.said[key] = bool(
                    self.dice.random() < (self.finds if near else self.false)
                )
            out[side] = {"says_closed": self.said[key]}
        return {"ways": out}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *_a, **_k: None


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
    eyes = EYES.get(name.split("+")[-1])
    d, w = (
        explorer("+".join(p for p in name.split("+") if p not in EYES) or "today"),
        Climb(seed),
    )
    cal = types.SimpleNamespace(
        crop=w.crop, boxes=lambda _f: {"health": bench.FULL}, layout=None
    )
    # no enemies and no key prompts in this land: looking for them costs most of the computing and changes nothing
    quick = (
        mock.patch.object(d.live.healthbar, "find", lambda *_a, **_k: []),
        mock.patch.object(d.detect, "f_prompt", lambda *_a, **_k: None),
    )
    with tempfile.TemporaryDirectory() as out, quick[0], quick[1], mock.patch.object(
        d.ex, "DOUBT", eyes[2] if eyes else d.ex.DOUBT
    ):
        a = types.SimpleNamespace(
            memory=None,
            seconds=SECONDS,
            out=Path(out),
            leave_corners=name != "plain",
            paths=True,
            room=1,
            way_eyes=Told(
                w,
                *eyes[:2],
                (0,) if "ahead" in name else (-45, 0, 45),
                name.endswith("hill"),
            )
            if eyes
            else None,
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
    from multiprocessing import get_context

    ap = argparse.ArgumentParser()
    ap.add_argument("ways")
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--work", type=int, default=4)
    ap.add_argument("--most", type=float, default=MOST)
    o = ap.parse_args()
    if o.out and o.out.exists():
        raise SystemExit(f"{o.out} is already there: the test is played once")
    cv2.setNumThreads(1)
    with get_context("spawn").Pool(o.work) as pool:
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
