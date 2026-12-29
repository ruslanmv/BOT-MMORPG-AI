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
from recovery import walk_label  # noqa: E402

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


def lesson(
    place,
    out: Path,
    display: str,
    mistakes: float,
    seed: int,
    student=None,
    beta: float = 1.0,
):
    """student (learn.Walker) + beta < 1: the student drives (1 - beta) of the time and the teacher only labels, so the
    lessons show the student's own mistakes with the teacher's right answer (DAgger)."""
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
        h[
            h >= 75
        ] = -1  # the map was read up to height 76: a top there is a taller mountain, not a plateau

        def plan(z0, x0):
            cells = shortest(h, (z0, x0), (gz - cz + r, gx - cx + r))
            return None if cells is None else [(x + cx - r + 0.5, z + cz - r + 0.5, h[z, x]) for z, x in cells]  # fmt: skip

        pts = plan(sz - cz + r, sx - cx + r)
        if pts is None:
            return {"seed": place["seed"], "error": "no way on the map"}
        replans, best, best_t, back_until = 0, 1e9, 0.0, -1.0
        g.cmd("look", x=sx, y=place["y"], z=sz, yaw=place["yaw"], pitch=0.14)
        time.sleep(5)
        g.quest("goal", x=gx, y=gy, z=gz, r=W.REACH)
        from player import Hand

        hand = Hand(g, pitch=8.0)
        hand.start()
        down, k, t0 = set(), 0, time.time()
        pics, acts, trace = [], [], []
        sent, drivers = [], []
        driven = 0
        if student is not None:
            student.reset_stream()
        off_until, off_by, last_pos, still = 0.0, 0.0, None, 0
        try:
            while (t := time.time() - t0) < W.SECONDS:
                w = g.quest("where")
                if w["done"]:
                    break
                px, pz = w["x"], w["z"]
                # the point of the way 3 blocks ahead of the nearest one, searched just around where we were
                window = range(max(0, k - 3), min(len(pts), k + 20))
                k = min(
                    window, key=lambda i: (pts[i][0] - px) ** 2 + (pts[i][1] - pz) ** 2
                )
                if len(pts) - k < best - 0.5:
                    best, best_t = len(pts) - k, t
                lost = (pts[k][0] - px) ** 2 + (pts[k][1] - pz) ** 2 > 9 or w[
                    "y"
                ] < pts[k][2] - 2.5
                if (t - best_t > 3.0 or lost) and t > back_until + 1.0:
                    # stuck, off the way, or in a hollow the map did not show: step back and plan again from here
                    z0, x0 = round(pz - 0.5) - cz + r, round(px - 0.5) - cx + r
                    if not lost:  # stuck in place: the next squares are not walkable after all (an overhang, a lip)
                        for q in pts[k + 1 : k + 3]:
                            bz, bx = (
                                int(q[1] - (cz - r) - 0.5),
                                int(q[0] - (cx - r) - 0.5),
                            )
                            if (
                                (bz, bx) != (z0, x0)
                                and 0 <= bz < h.shape[0]
                                and 0 <= bx < h.shape[1]
                            ):
                                h[bz, bx] = -1
                    new = (
                        plan(z0, x0)
                        if 0 <= z0 < h.shape[0] and 0 <= x0 < h.shape[1]
                        else None
                    )
                    if new:
                        pts, k = new, 0
                    replans += 1
                    best, best_t, back_until = 1e9, t, t + 0.6
                tx, tz, ty = pts[min(len(pts) - 1, k + 3)]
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
                backing = t < back_until
                forward = abs(act_turn) < 50 and not backing
                jump = forward and (ty > w["y"] + 0.4 or still >= 4)
                driver = "recovery" if backing else "teacher"
                rgb = g.shot()
                if (
                    student is not None
                ):  # the student sees every picture (its memory needs them), drives some of them
                    s_turn, s_walk, s_jump = student.stream(
                        np.asarray(Image.fromarray(rgb).resize(PIC, Image.BILINEAR))
                    )
                    if rnd.random() > beta and not backing:
                        act_turn, forward, jump = s_turn, s_walk, s_jump
                        driven += 1
                        driver = "student"
                # Keep the clean action separate from DART noise and student commands.
                # The existing three outputs cannot encode reverse. Save it alongside.
                label = walk_label(turn, ty > w["y"] + 0.4 or still >= 4, backing)
                pics.append(
                    np.asarray(Image.fromarray(rgb).resize(PIC, Image.BILINEAR))
                )
                acts.append([label.turn, label.longitudinal > 0, label.jump])
                trace.append(
                    [round(t, 1), round(px, 1), round(pz, 1), round(w["dist"], 1)]
                )
                hy, _ = hand.now()
                hand.aim(hy + max(-40.0, min(40.0, act_turn)), 8.0)
                want_keys = ({"w"} if forward else set()) | (
                    {"space"} if jump else set()
                )
                want_keys |= {"s", "space"} if backing else set()
                for key in down - want_keys:
                    g.key_up(key)
                for key in want_keys - down:
                    g.key_down(key)
                down = want_keys
                drivers.append(driver)
                sent.append(
                    [
                        max(-40.0, min(40.0, act_turn)),
                        "w" in down,
                        "space" in down,
                        "s" in down,
                    ]
                )
                time.sleep(max(0.0, 1 / HZ - (time.time() - t0 - t)))
        finally:
            for key in down:
                g.key_up(key)
            hand.live = False
        w = g.quest("where")
    name = f"{place['seed']}-{seed}"
    np.savez_compressed(
        out / f"{name}.npz",
        pics=np.stack(pics),
        acts=np.array(acts, np.float32),
        executed=np.array(sent, np.float32),
        driver=np.array(drivers),
    )
    res = {"seed": place["seed"], "take": seed, "arrived": w["done"], "seconds": round(w["seconds"], 1), "left_m": round(w["dist"], 1),
           "pictures": len(pics), "way_m": place["way_m"], "replans": replans, "mistakes": mistakes, "student_share": round(driven / max(1, len(pics)), 2)}  # fmt: skip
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
    ap.add_argument(
        "--student",
        help="a trained walker (learn.py model.pt): it drives part of the time (DAgger)",
    )
    ap.add_argument(
        "--beta",
        type=float,
        default=0.5,
        help="share of moments the teacher drives when --student",
    )
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    only = {int(v) for v in a.only.split(",")} if a.only else None
    walker = None
    if a.student:
        import torch

        from learn import Walker

        torch.set_num_threads(
            1
        )  # one core: with several, torch fights other jobs and the walk drops to ~1 decision/s
        walker = Walker().eval()
        walker.load_state_dict(torch.load(a.student, weights_only=True))
    for place in json.loads(Path(a.places).read_text()):
        if only is not None and place["seed"] not in only:
            continue
        for take in range(a.takes):
            r = lesson(
                place,
                out,
                a.display,
                a.mistakes,
                seed=place["seed"] * 10 + take,
                student=walker,
                beta=a.beta,
            )
            print(json.dumps(r), flush=True)
            with open(out / "results.jsonl", "a") as f:
                f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
