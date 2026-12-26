"""M1 teacher: walks to the marker along the shortest walkable way, using the game's map (dev only).

The teacher may read the map and its position (it is how lessons get their right answers); the student never does.
While walking it records what the student will get, the game picture, together with the right action each moment:
how far to turn (degrees, + = right), walk or not, jump or not. --mistakes makes the teacher sometimes turn off course
on purpose for a moment and then correct itself, so the lessons also show how to come back.

  python devtools/open_world/teach.py --places FILE.json --out DIR [--only 21001] [--mistakes 0.15] [--display :95]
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
import walk as W  # noqa: E402

sys.path.insert(0, str(HERE.parent / "luanti_wood"))

HZ, PIC = 10.0, (160, 90)


def shortest(h, start, goal):
    """Cells of the shortest walkable way (same steps as walk.way: 1 up, 3 down, no water, no corner cutting)."""
    n = h.shape[0]
    far = np.full(h.shape, np.inf)
    prev = {}
    far[start] = 0
    todo = [(0.0, start)]
    while todo:
        d, (z, x) = heapq.heappop(todo)
        if (z, x) == goal:
            break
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
                continue
            # keep away from edges and water a little: a cell next to a drop or water costs more
            edge = sum(1 for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1))
                       if 0 <= p < n and 0 <= q < n and (h[p, q] < 1 or h[p, q] - h[a, b] > 1 or h[a, b] - h[p, q] > 3))  # fmt: skip
            q = d + math.hypot(dz, dx) + 0.6 * edge
            if q < far[a, b]:
                far[a, b] = q
                prev[(a, b)] = (z, x)
                heapq.heappush(todo, (q, (a, b)))
    if goal not in prev:
        return None
    out = [goal]
    while out[-1] != start:
        out.append(prev[out[-1]])
    return out[::-1]


def wrap(deg):
    return (deg + 180) % 360 - 180


def lesson(place, out: Path, display: str, mistakes: float, seed: int):
    from PIL import Image

    rnd = random.Random(seed)
    sx, sz = place["x"], place["z"]
    gx, gy, gz = place["goal"]
    cx, cz = round((sx + gx) / 2), round((sz + gz) / 2)
    r = int(max(abs(gx - sx), abs(gz - sz)) / 2 + 16)
    port = 30000 + int(display[1:])
    with tempfile.TemporaryDirectory(prefix="teach-") as tmp, W.World(tmp, place["seed"], view_range=100, display=display, port=port) as g:  # fmt: skip
        s = g.cmd("surface", x=cx, z=cz, r=r, y0=-4, y1=76, timeout=240)
        h = np.array(s["heights"], int).reshape(2 * r + 1, 2 * r + 1)
        way = shortest(h, (sz - cz + r, sx - cx + r), (gz - cz + r, gx - cx + r))
        if way is None:
            return {"seed": place["seed"], "error": "no way on the map"}
        pts = [(x + cx - r + 0.5, z + cz - r + 0.5, h[z, x]) for z, x in way]
        g.cmd("look", x=sx, y=place["y"], z=sz, yaw=place["yaw"], pitch=0.14)
        time.sleep(5)
        g.quest("goal", x=gx, y=gy, z=gz, r=W.REACH)
        from player import Hand

        hand = Hand(g, pitch=8.0)
        hand.start()
        down, k, t0 = set(), 0, time.time()
        pics, acts, trace = [], [], []
        off_until, off_by, last_pos, still = 0.0, 0.0, None, 0
        try:
            while (t := time.time() - t0) < W.SECONDS:
                w = g.quest("where")
                if w["done"]:
                    break
                px, pz = w["x"], w["z"]
                # the point of the way 5 blocks ahead of the nearest one
                near = min(
                    range(len(pts)),
                    key=lambda i: (pts[i][0] - px) ** 2 + (pts[i][1] - pz) ** 2,
                )
                k = max(k, near)
                tx, tz, ty = pts[min(len(pts) - 1, k + 5)]
                want = math.degrees(math.atan2(-(tx - px), tz - pz))
                turn = wrap(math.degrees(w["yaw"]) - want)  # + = turn right
                if (
                    t > off_until and rnd.random() < mistakes / HZ * 2
                ):  # a mistake on purpose, corrected after
                    off_until, off_by = (
                        t + rnd.uniform(0.6, 1.4),
                        rnd.choice((-1, 1)) * rnd.uniform(35, 70),
                    )
                act_turn = turn + (off_by if t < off_until else 0)
                moved = (
                    last_pos is not None
                    and math.hypot(px - last_pos[0], pz - last_pos[1]) > 0.15
                )
                still = 0 if moved or last_pos is None else still + 1
                last_pos = (px, pz)
                forward = abs(act_turn) < 50
                jump = forward and (ty > w["y"] + 0.4 or still >= 4)
                rgb = g.shot()
                label_turn = turn  # the RIGHT action, also during a mistake: the student learns to come back
                pics.append(
                    np.asarray(Image.fromarray(rgb).resize(PIC, Image.BILINEAR))
                )
                acts.append(
                    [
                        label_turn,
                        float(abs(label_turn) < 50),
                        float(ty > w["y"] + 0.4 or still >= 4),
                    ]
                )
                trace.append(
                    [round(t, 1), round(px, 1), round(pz, 1), round(w["dist"], 1)]
                )
                hy, _ = hand.now()
                hand.aim(hy + max(-40.0, min(40.0, act_turn)), 8.0)
                want_keys = ({"w"} if forward else set()) | (
                    {"space"} if jump else set()
                )
                for key in down - want_keys:
                    g.key_up(key)
                for key in want_keys - down:
                    g.key_down(key)
                down = want_keys
                time.sleep(max(0.0, 1 / HZ - (time.time() - t0 - t)))
        finally:
            for key in down:
                g.key_up(key)
            hand.live = False
        w = g.quest("where")
    name = f"{place['seed']}-{seed}"
    np.savez_compressed(
        out / f"{name}.npz", pics=np.stack(pics), acts=np.array(acts, np.float32)
    )
    res = {"seed": place["seed"], "take": seed, "arrived": w["done"], "seconds": round(w["seconds"], 1), "left_m": round(w["dist"], 1),
           "pictures": len(pics), "way_m": place["way_m"], "planned_m": round(len(pts), 1), "mistakes": mistakes}  # fmt: skip
    (out / f"{name}.json").write_text(json.dumps({**res, "trace": trace}))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--places", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only")
    ap.add_argument("--takes", type=int, default=1)
    ap.add_argument("--mistakes", type=float, default=0.0)
    ap.add_argument("--display", default=":95")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    only = {int(v) for v in a.only.split(",")} if a.only else None
    for place in json.loads(Path(a.places).read_text()):
        if only is not None and place["seed"] not in only:
            continue
        for take in range(a.takes):
            r = lesson(
                place, out, a.display, a.mistakes, seed=place["seed"] * 10 + take
            )
            print(json.dumps(r), flush=True)
            with open(out / "results.jsonl", "a") as f:
                f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
