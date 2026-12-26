"""M1, walk to the marker (docs/open-world-m1-task.md): fair start and goal places, the simple players, the referee.

python devtools/open_world/walk.py places --seeds 13001-13040 --out FILE.json       (looks at the map only, no player)
python devtools/open_world/walk.py run --places FILE.json --player run|slip --out DIR [--only 13001,13002]
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from world import World  # noqa: E402
from recovery import WalkSupervisor  # noqa: E402

SECONDS, REACH, R = 120.0, 4.0, 80
FOV_Y = 72.0


# -- fair places: from the game's map only, before any player runs -------------------------------------------------
def way(h, start):
    """Shortest walkable way from start (row z, column x) to everywhere: 1 block up, at most 3 down, no water or trees."""
    n = h.shape[0]
    far = np.full(h.shape, np.inf)
    far[start] = 0
    todo = [(0.0, start)]
    while todo:
        d, (z, x) = heapq.heappop(todo)
        if d > far[z, x]:
            continue
        for dz, dx in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):  # fmt: skip
            a, b = z + dz, x + dx
            if not (0 <= a < n and 0 <= b < n) or h[a, b] < 1:
                continue
            up = h[a, b] - h[z, x]
            if up > 1 or up < -3:
                continue
            if dz and dx and (h[z, b] < 1 or h[a, x] < 1 or h[z, b] > h[z, x] or h[a, x] > h[z, x]):  # fmt: skip
                continue  # no cutting of corners
            q = d + math.hypot(dz, dx)
            if q < far[a, b]:
                far[a, b] = q
                heapq.heappush(todo, (q, (a, b)))
    return far


def find_place(g, seed, version=1):
    rnd = random.Random(seed)
    for cx, cz in [(0, 0), (260, 0), (0, 260), (-260, 0), (0, -260), (400, 400), (-400, -400)]:  # fmt: skip
        s = g.cmd("surface", x=cx, z=cz, r=R, y0=-4, y1=76, timeout=150)
        h = np.array(s["heights"], int).reshape(2 * R + 1, 2 * R + 1)  # h[z, x]
        h[
            h >= 75
        ] = -1  # the map was read up to height 76: a top there is a taller mountain, not a plateau
        good = np.argwhere((h >= 1) & (h <= 70))
        if len(good) < 2000:
            continue
        for _ in range(12):
            z0, x0 = good[rnd.randrange(len(good))]
            if not 5 < z0 < 2 * R - 5 or not 5 < x0 < 2 * R - 5:
                continue
            far = way(h, (z0, x0))
            d = np.hypot(good[:, 0] - z0, good[:, 1] - x0)
            f = far[good[:, 0], good[:, 1]]
            if version == 1:
                ok = good[(d >= 60) & (d <= 150) & (f <= 2 * d)]
            else:  # worlds v2 (docs/open-world-m1-task.md): something is in the way, so running straight is not enough
                ok = good[(d >= 70) & (d <= 150) & (f >= 1.25 * d) & (f <= 2.2 * d)]
            if len(ok) < 50:
                continue
            z1, x1 = ok[rnd.randrange(len(ok))]
            return {"seed": seed, "x": int(x0) + cx - R, "y": int(h[z0, x0]) + 0.51, "z": int(z0) + cz - R,
                    "yaw": round(rnd.uniform(0, 2 * math.pi), 4), "goal": [int(x1) + cx - R, int(h[z1, x1]), int(z1) + cz - R],
                    "straight_m": round(float(math.hypot(z1 - z0, x1 - x0)), 1), "way_m": round(float(far[z1, x1]), 1)}  # fmt: skip
    return None


# -- the marker, seen in the picture by its colours ----------------------------------------------------------------
def find_marker(rgb):
    """(column, row) of the yellow diamond, or None: orange-yellow around a nearly white heart, small and compact."""
    import cv2

    p = rgb.astype(int)
    yellow = (abs(p[..., 0] - 255) < 14) & (abs(p[..., 1] - 205) < 16) & (abs(p[..., 2] - 50) < 40)  # fmt: skip
    white = (p[..., 0] > 240) & (p[..., 1] > 232) & (p[..., 2] > 150) & (p[..., 2] < 235)  # fmt: skip
    n, _, st, c = cv2.connectedComponentsWithStats(yellow.astype(np.uint8), connectivity=8)  # fmt: skip
    best = None
    for i in range(1, n):
        x, y, w, hh, area = st[i]
        if not (6 <= w <= 40 and 6 <= hh <= 40 and 0.6 < w / hh < 1.7 and area > 0.2 * w * hh):  # fmt: skip
            continue
        q = (
            w // 4,
            hh // 4,
        )  # the white heart must be in the middle (snow around the marker does not count)
        box = area, white[y + q[1] : y + hh - q[1], x + q[0] : x + w - q[0]].sum()
        if box[0] < 14 or box[1] < 3:
            continue
        if best is None or box[0] > best[0]:
            best = (box[0], c[i])
    return None if best is None else (float(best[1][0]), float(best[1][1]))


# -- the simple players --------------------------------------------------------------------------------------------
class Simple:
    """run: turn to the marker and run straight. slip: also jump and walk sideways for a moment when it stops moving."""

    def __init__(self, g, kind, seed):
        from player import Hand

        self.g, self.kind, self.rnd = g, kind, random.Random(seed)
        self.hand = Hand(g, pitch=8.0)
        self.hand.start()
        self.down, self.small, self.still, self.until, self.side = set(), None, 0, 0.0, "a"  # fmt: skip
        self.f = g.size[1] / 2 / math.tan(math.radians(FOV_Y / 2))

    def keys(self, *want):
        for k in self.down - set(want):
            self.g.key_up(k)
        for k in set(want) - self.down:
            self.g.key_down(k)
        self.down = set(want)

    def step(self, rgb, t):
        yaw, _ = self.hand.now()
        m = find_marker(rgb)
        if m is None:
            if abs(self.hand.gap()[0]) < 3:
                self.hand.aim(yaw + 55, 8)
            self.keys()
            return None
        turn = math.degrees(math.atan2(m[0] - self.g.size[0] / 2, self.f))
        self.hand.aim(yaw + turn, 8)
        small = rgb[::8, ::8].astype(int)
        if self.small is not None and "w" in self.down and t > self.until:
            self.still = self.still + 1 if (abs(small - self.small) > 12).mean() < 0.02 else 0  # fmt: skip
        self.small = small
        if self.kind == "slip" and self.still >= 5:
            self.still, self.until, self.side = 0, t + self.rnd.uniform(0.8, 2.0), self.rnd.choice("ad")  # fmt: skip
        if t < self.until:
            self.keys("w", self.side, "space")
        else:
            self.keys(*(["w"] if abs(turn) < 35 else []))
        return m

    def stop(self):
        self.keys()
        self.hand.live = False


class Student(Simple):
    """The trained walker (learn.py): sees only the picture, decides turn / walk / jump 10 times a second."""

    def __init__(self, g, kind, seed, model):
        import torch

        from learn import Walker

        torch.set_num_threads(
            1
        )  # one core: with several, torch fights other jobs and decisions get too slow
        self.net = Walker().eval()
        self.net.load_state_dict(
            torch.load(model, map_location="cpu", weights_only=True)
        )
        super().__init__(g, kind, seed)
        if kind == "supervised":
            self.supervisor = WalkSupervisor(self.net, find_marker)

    def send(self, command):
        yaw, _ = self.hand.now()
        self.hand.aim(yaw + command.turn, 8.0)
        self.keys(*command.keys())

    def step(self, rgb, t):
        from PIL import Image

        small = np.asarray(Image.fromarray(rgb).resize((160, 90), Image.BILINEAR))
        turn, walk, jump = self.net.stream(small)
        yaw, _ = self.hand.now()
        self.hand.aim(yaw + turn, 8.0)
        self.keys(*(["w"] if walk else []), *(["space"] if jump else []))
        return None


STUDENT_MODEL = None


def one(place, kind, out, display):
    with tempfile.TemporaryDirectory(prefix="walk-") as tmp, World(tmp, place["seed"], view_range=100, display=display, port=30000 + int(display[1:])) as g:  # fmt: skip
        g.cmd("survey", timeout=90, x=place["x"], z=place["z"], r=60, spots=1)
        g.cmd("look", x=place["x"], y=place["y"], z=place["z"], yaw=place["yaw"], pitch=0.14)  # fmt: skip
        time.sleep(5)
        x, y, z = place["goal"]
        p = (
            Student(g, kind, place["seed"], STUDENT_MODEL)
            if kind in ("student", "supervised")
            else Simple(g, kind, place["seed"])
        )
        t0, trace, next_look, steps = time.monotonic(), [], 0.0, 0
        modes = []

        def remaining():
            return SECONDS - (time.monotonic() - t0)

        try:
            g.quest("goal", x=x, y=y, z=z, r=REACH)
            while remaining() > 0:
                t = time.monotonic() - t0
                rgb = g.shot()
                if kind == "supervised":
                    if not p.supervisor.step(rgb, p.send, lambda: remaining() > 0):
                        break
                    m = None
                    if not modes or modes[-1][1] != p.supervisor.mode:
                        modes.append([round(t, 3), p.supervisor.mode])
                    if p.supervisor.mode == "stop":
                        break
                else:
                    m = p.step(rgb, t)
                steps += 1
                if t >= next_look and remaining() > 0.1:
                    # Only the referee may see positions. A blocked poll must release keys.
                    w = g.quest("where", timeout=min(1.0, remaining()))
                    trace.append([round(t, 1), round(w["x"], 1), round(w["y"], 1), round(w["z"], 1), round(w["dist"], 1), m, steps])  # fmt: skip
                    next_look = t + 1
                    if w["done"]:
                        break
                time.sleep(max(0, min(remaining(), 0.1 - (time.monotonic() - t0 - t))))
        finally:
            p.stop()
        w = g.quest("where")
        r = {"seed": place["seed"], "player": kind, "arrived": w["done"] and w["seconds"] <= SECONDS, "seconds": round(w["seconds"], 1),
             "left_m": round(w["dist"], 1), "closest_m": min([q[4] for q in trace]+[w["dist"]]), "straight_m": place["straight_m"], "way_m": place["way_m"]}  # fmt: skip
        if kind == "supervised":
            r["mode_changes"] = modes
        from PIL import Image

        Image.fromarray(g.shot()).save(out / f"{place['seed']}-{kind}.png")
        (out / f"{place['seed']}-{kind}.trace.json").write_text(json.dumps(trace))
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["places", "run"])
    ap.add_argument("--seeds")
    ap.add_argument("--places")
    ap.add_argument(
        "--player", choices=("run", "slip", "student", "supervised"), default="run"
    )
    ap.add_argument("--model", help="--player student: the trained walker (learn.py)")
    ap.add_argument("--only")
    ap.add_argument(
        "--worlds",
        type=int,
        default=2,
        help="world version of the task page (2 since 2026-12-26)",
    )
    ap.add_argument("--display", default=":96")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    if a.what == "places":
        lo, _, hi = a.seeds.partition("-")
        rows = []
        for seed in range(int(lo), int(hi or lo) + 1):
            with tempfile.TemporaryDirectory(prefix="walk-") as tmp, World(tmp, seed, view_range=30, display=a.display, port=30000 + int(a.display[1:])) as g:  # fmt: skip
                p = find_place(g, seed, a.worlds)
            print(json.dumps(p or {"seed": seed, "valid": False}), flush=True)
            rows += [p] if p else []
            out.write_text(json.dumps(rows, indent=1))
        return 0
    if a.player in ("student", "supervised") and not a.model:
        ap.error("A trained walker is required. Supply --model.")
    out.mkdir(parents=True, exist_ok=True)
    global STUDENT_MODEL
    STUDENT_MODEL = a.model
    only = {int(v) for v in a.only.split(",")} if a.only else None
    for place in json.loads(Path(a.places).read_text()):
        if only is None or place["seed"] in only:
            if a.player == "supervised" and place["seed"] not in range(23001, 23041):
                ap.error("The experimental supervisor uses practice seeds 23001–23040")
            r = one(place, a.player, out, a.display)
            print(json.dumps(r), flush=True)
            with open(out / "results.jsonl", "a") as f:
                f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
