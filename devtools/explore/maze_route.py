"""The old method in a maze, as a fair opponent (docs/explore-engine.md, baseline a): it learns ONE route by heart.

  python devtools/explore/maze_route.py learn --out DIR [--seed 31050]          eight teacher walks, then training
  python devtools/explore/maze_route.py play --net DIR/route.pt --seeds 33001-33005 --out DIR

The same network and the same training as the Veloren walker (devtools/veloren/picture_lesson.py): two pictures, now and
half a second ago; it answers hold W, jump, turn. No map, no destination picture. Judged like every other player.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import tempfile
import time
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parent / "veloren"),
    str(HERE.parent / "windows_pc"),
]
from maze import STEP, Maze  # noqa: E402

TICK, BACK, WALKS, AHEAD = 0.1, 5, 8, 2.0
TURN_MAX = math.radians(20)  # per picture


def aim(line: list, pos: tuple, yaw: float) -> tuple:
    """The teacher: (hold W, turn) towards the point ``AHEAD`` metres further along the line. Angles in radians, right = +."""
    best, at = 1e9, (0, 0.0)
    for i, (a, b) in enumerate(zip(line, line[1:])):
        dx, dz = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dz)
        u = max(0.0, min(n, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dz) / n))
        d = math.hypot(pos[0] - a[0] - dx * u / n, pos[1] - a[1] - dz * u / n)
        if d < best - 1e-6:
            best, at = d, (i, u)
    i, u = at
    left = AHEAD
    while True:
        a, b = line[i], line[i + 1]
        n = math.hypot(b[0] - a[0], b[1] - a[1])
        if u + left <= n or i == len(line) - 2:
            k = min(1.0, (u + left) / n)
            break
        left, i, u = left - (n - u), i + 1, 0.0
    to = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    want = math.atan2(to[0] - pos[0], to[1] - pos[1])  # 0 = north, east = +
    off = (want - yaw + math.pi) % (2 * math.pi) - math.pi
    return abs(off) < 0.6, max(-TURN_MAX, min(TURN_MAX, 0.5 * off))


class Body:
    """Hands and eyes shared by teacher and network: a picture every tenth of a second, W, and the mouse."""

    def __init__(self, w, first: int):
        from maze_play import TURN
        from player import Hand

        self.w, self.first = w, math.radians(TURN[first] + 90)  # 0 = north
        self.hand, self.down = Hand(w, pitch=0.0), False
        self.hand.start()

    def picture(self):
        from PIL import Image

        return np.asarray(
            Image.fromarray(self.w.shot()).resize((160, 90), Image.BILINEAR)
        )

    def yaw(self) -> float:
        return self.first + math.radians(self.hand.now()[0])

    def act(self, walk: bool, turn: float):
        if walk != self.down:
            (self.w.key_down if walk else self.w.key_up)("w")
            self.down = walk
        self.hand.aim(self.hand.now()[0] + math.degrees(turn), 0.0)

    def stop(self):
        self.hand.live = False
        self.w.release_all()


def lesson(w, maze: Maze, rng: random.Random, seconds=120.0) -> tuple:
    """One teacher walk of the route, now and then pushed aside so the way back is learned too. (pictures+labels, arrived)"""
    cells = maze.path(maze.start, maze.goal)
    line = [maze.centre(c) for c in cells]
    first = STEP.index((cells[1][0] - cells[0][0], cells[1][1] - cells[0][1]))
    w.put(
        cells[0],
        first,
        math.radians(rng.uniform(-10, 10)),
        (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)),
    )
    time.sleep(0.8)
    b, keep, push, due = Body(w, first), [], (0.0, 0.0), rng.uniform(2, 5)
    t0 = tick = time.perf_counter()
    try:
        while (t := time.perf_counter() - t0) < seconds:
            pic, p = b.picture(), w.ask("where")
            if w.cell() == maze.goal:
                return keep, True
            walk, turn = aim(line, (p["x"], p["z"]), b.yaw())
            keep.append((pic, len(keep), walk, False, turn / TURN_MAX))
            if t > due:
                push = (
                    t + rng.uniform(0.3, 0.7),
                    rng.choice((-1, 1)) * rng.uniform(0.05, 0.15),
                )
                due = t + rng.uniform(3, 7)
            b.act(walk, push[1] if t < push[0] else turn)
            tick = max(tick + TICK, time.perf_counter())
            time.sleep(max(0.0, tick - time.perf_counter()))
    finally:
        b.stop()
    return keep, False


def learn(a) -> int:
    import picture_lesson as le
    from maze_world import MazeWorld

    out, maze = Path(a.out), Maze(a.seed)
    out.mkdir(parents=True, exist_ok=True)
    files, tries = sorted(out.glob("walk*.npz")), 0
    files = [f for f in files if ".part" not in f.name]
    if len(files) < WALKS:
        with tempfile.TemporaryDirectory(prefix="explore-route-") as tmp:
            with MazeWorld(
                tmp, maze, display=a.display, port=30000 + int(a.display[1:])
            ) as w:
                time.sleep(3)
                while len(files) < WALKS and tries < WALKS + 4:
                    tries += 1
                    keep, ok = lesson(w, maze, random.Random(tries))
                    print(
                        json.dumps(
                            {"walk": tries, "arrived": ok, "pictures": len(keep)}
                        ),
                        flush=True,
                    )
                    if ok:
                        files.append(out / f"walk{len(files)}.npz")
                        le.save_run(files[-1], keep)
    if len(files) < WALKS:
        raise SystemExit("the teacher did not arrive eight times")
    print(json.dumps(le.train(files, out / "route.pt", a.epochs)), flush=True)
    return 0


def judge(w, net, maze: Maze, seconds: float, explore: float) -> dict:
    """Same start, same clock and same end as maze_play.referee; the destination picture is of no use to this player."""
    from maze_play import settled

    rnd = np.random.default_rng(maze.seed)
    ways = [
        d
        for d, (dx, dz) in enumerate(STEP)
        if (maze.goal[0] + dx, maze.goal[1] + dz) in maze.open(maze.goal)
    ]
    rnd.choice(ways)  # the destination picture's way: the same draw as every player
    first = int(rnd.integers(4))
    w.put(maze.start, first)
    settled(
        w, at_most=5.0, must=False
    )  # the clock starts when the player can see (found by the video session)
    b, past, seen, took = Body(w, first), deque(maxlen=BACK + 1), set(), []
    t0 = tick = last = time.perf_counter()
    reached = None
    try:
        while (t := time.perf_counter() - t0) < seconds:
            past.append(b.picture())
            walk, _jump, turn = net(past)
            b.act(walk, turn)
            cell = w.cell()  # the referee's look
            seen.add(cell)
            if t >= explore and cell == maze.goal:
                reached = round(t - explore, 1)
                break
            tick = max(tick + TICK, time.perf_counter())
            time.sleep(max(0.0, tick - time.perf_counter()))
            took.append(time.perf_counter() - last)
            last = time.perf_counter()
    finally:
        b.stop()
    return {"maze": maze.seed, "player": "one route by heart", "end": "time" if reached is None else "reached",
            "reached_after_s": reached, "seconds": round(t), "cells_seen": len(seen - {None}),
            "ms_between_decisions": round(1000 * float(np.median(took)))}  # fmt: skip


def play(a) -> int:
    import picture_env as pe
    import picture_lesson as le
    import torch
    from maze_world import MazeWorld

    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    if seeds[-1] >= 37000:
        raise SystemExit("37xxx are the final's mazes: played once, by the final only")
    torch.set_num_threads(1)
    player = le.NetPlayer(Path(a.net))

    def net(past):
        w, j, turn = player(past)
        return w, j, turn / pe.TURN_MAX * TURN_MAX

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="explore-route-") as tmp:
        with MazeWorld(
            tmp, Maze(seeds[0]), display=a.display, port=30000 + int(a.display[1:])
        ) as w:
            for s in seeds:
                w.build(Maze(s))
                time.sleep(3)
                r = judge(w, net, w.maze, a.seconds, a.explore)
                print(json.dumps(r), flush=True)
                with open(out / "results.jsonl", "a") as f:
                    f.write(json.dumps(r) + "\n")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    n = sub.add_parser("learn")
    n.add_argument("--out", required=True)
    n.add_argument("--seed", type=int, default=31050)
    n.add_argument("--epochs", type=int, default=12)
    n.add_argument("--display", default=":95")
    p = sub.add_parser("play")
    p.add_argument("--net", required=True)
    p.add_argument("--seeds", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--seconds", type=float, default=300)
    p.add_argument("--explore", type=float, default=120)
    p.add_argument("--display", default=":95")
    a = ap.parse_args(argv)
    return {"learn": learn, "play": play}[a.what](a)


if __name__ == "__main__":
    raise SystemExit(main())
