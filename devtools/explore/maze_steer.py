"""Learned walking for the explore engine: one picture and its own step count in, the next tenth of a second out.

    python devtools/explore/maze_steer.py record --seeds 31001-31020 --out .dev-data/explore/steer/train --display :96
    python devtools/explore/maze_steer.py train --data .dev-data/explore/steer/train --eyes eyes.pt --out .dev-data/explore/steer/net
    python devtools/explore/maze_steer.py check --data .dev-data/explore/steer/check --net .dev-data/explore/steer/net/steer.pt

The memory chooses the way (the goal); this network walks one corridor that way: how far ahead, how far to the side, how
much to turn, and "this way is shut". It learns by imitation: in training mazes the recorder puts the player at exact
spots, takes the picture and writes down what a teacher who knows the spot would do. ``--poses`` records the spots the
network itself got to while playing, with the teacher's move there (DAgger).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "luanti_wood")]
from maze_eyes import Eyes, tensor  # noqa: E402

RIGHT = (3, 2, 0, 1)  # which way is on the right when it looks east, west, north, south
CORRIDOR, TICK, SPEED = 3.0, 0.1, 4.0  # metres, seconds per decision, metres per second
FULL = TICK * SPEED  # the furthest one decision can go
SIGHT = 1.2  # it says how far the next place is, up to this
LEAD = 0.33  # metres it still rolls on between seeing and stopping (measured in the game, 13 corridors)


def teacher(done: float, side: float, turned: float, is_open: bool):
    """The right move: metres still to go (up to ``SIGHT``), metres to the right, degrees to the right, shut?

    done: metres from the middle of the place it left; side: metres right of the corridor's middle; turned: degrees it
    looks too far right.
    """
    ahead = min(SIGHT, max(0.0, CORRIDOR - done)) if is_open else 0.0
    return (
        ahead,
        float(np.clip(-side, -FULL, FULL)),
        float(np.clip(-turned, -15, 15)),
        float(not is_open),
    )


class Steer(nn.Module):
    def __init__(self):
        super().__init__()
        self.body = Eyes().body  # starts from the trained eyes
        with torch.no_grad():
            n = self.body(torch.zeros(1, 3, 90, 160)).flatten(1).shape[1]
        self.head = nn.Sequential(nn.Linear(n + 1, 128), nn.ReLU(), nn.Linear(128, 4))

    def forward(self, x, steps):
        """steps: metres it believes it walked from its own keys."""
        h = self.body(x).flatten(1)
        y = self.head(torch.cat([h, steps[:, None] / CORRIDOR], 1))
        return torch.stack([y[:, 0] * SIGHT, y[:, 1] * FULL, y[:, 2] * 15, y[:, 3]], 1)


# ---------------------------------------------------------------------- recording
def spots(maze, n: int, rnd):
    """Random spots on the way from a place to its neighbour, a bit off and a bit turned; some in front of a wall."""
    from maze import STEP

    cells = list(maze.cells())
    for _ in range(n):
        c = cells[int(rnd.integers(len(cells)))]
        near = maze.open(c)
        free = [d for d, (dx, dy) in enumerate(STEP) if (c[0] + dx, c[1] + dy) in near]
        shut = [d for d in range(4) if d not in free]
        is_open = not shut or rnd.random() < 0.85
        way = int(rnd.choice(free if is_open else shut))
        done = float(rnd.uniform(-0.6, 3.5 if is_open else 0.65))
        yield (
            c,
            way,
            done,
            float(rnd.uniform(-0.65, 0.65)),
            float(np.clip(rnd.normal(0, 6), -20, 20)),
            is_open,
        )


def record(a) -> int:
    from maze import STEP, Maze
    from maze_world import MazeWorld
    from PIL import Image

    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    if seeds[-1] >= 33000:
        raise SystemExit("record only training (31xxx) and check mazes (32xxx)")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    todo = [s for s in seeds if not (out / f"{s}.npz").exists()]
    if not todo:
        return 0
    with tempfile.TemporaryDirectory(prefix="explore-steer-") as tmp:
        with MazeWorld(
            tmp, Maze(todo[0]), display=a.display, port=30000 + int(a.display[1:])
        ) as w:
            for s in todo:
                t0, rnd = time.time(), np.random.default_rng(s)
                w.build(Maze(s))
                time.sleep(1.5)
                if a.poses:
                    rows = [
                        json.loads(x)
                        for x in (Path(a.poses) / f"{s}.jsonl").read_text().splitlines()
                    ]
                    todo_spots = [
                        (
                            tuple(r["cell"]),
                            r["way"],
                            r["done"],
                            r["side"],
                            r["turned"],
                            r["open"],
                            r["steps"],
                        )
                        for r in rows
                    ]
                else:
                    todo_spots = [
                        (*x, x[2] + float(rnd.normal(0, 0.25)))
                        for x in spots(w.maze, a.pictures, rnd)
                    ]
                pics, steps, acts = [], [], []
                for c, way, done, side, turned, is_open, walked in todo_spots:
                    (fx, fz), (rx, rz) = STEP[way], STEP[RIGHT[way]]
                    w.put(
                        c,
                        way,
                        -math.radians(turned),
                        (fx * done + rx * side, fz * done + rz * side),
                    )
                    time.sleep(0.12)
                    pics.append(
                        np.asarray(
                            Image.fromarray(w.shot()).resize((160, 90), Image.BILINEAR)
                        )
                    )
                    steps.append(walked)
                    acts.append(teacher(done, side, turned, is_open))
                np.savez_compressed(
                    out / f"{s}.part.npz",
                    pics=np.stack(pics),
                    steps=np.float32(steps),
                    acts=np.float32(acts),
                )
                (out / f"{s}.part.npz").rename(out / f"{s}.npz")
                print(
                    json.dumps(
                        {
                            "maze": s,
                            "pictures": len(pics),
                            "seconds": round(time.time() - t0),
                        }
                    ),
                    flush=True,
                )
    return 0


def load(folders):
    d = [
        np.load(f, allow_pickle=False)
        for x in folders
        for f in sorted(Path(x).glob("*.npz"))
        if ".part" not in f.name
    ]
    return [np.concatenate([x[k] for x in d]) for k in ("pics", "steps", "acts")]


# ---------------------------------------------------------------------- learning
def train(a) -> int:
    torch.manual_seed(0)
    torch.set_num_threads(a.threads)
    pics, steps, acts = load(a.data)
    net, out, t0 = Steer(), Path(a.out), time.time()
    eyes = torch.load(a.eyes, weights_only=True)
    net.body.load_state_dict(
        {k[5:]: v for k, v in eyes.items() if k.startswith("body.")}
    )
    out.mkdir(parents=True, exist_ok=True)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    size, n = 64, len(pics)
    plan = torch.optim.lr_scheduler.OneCycleLR(
        opt, 2e-3, total_steps=a.epochs * math.ceil(n / size)
    )
    rnd = np.random.default_rng(0)
    for ep in range(a.epochs):
        net.train()
        order, tot = rnd.permutation(n), 0.0
        for i in range(0, n, size):
            v = order[i : i + size]
            x = tensor(pics[v])
            x = x * (1 + 0.15 * torch.randn(len(x), 1, 1, 1)) + 0.1 * torch.randn(
                len(x), 3, 1, 1
            )
            y = net(x, torch.from_numpy(steps[v]))
            loss = cost(y, torch.from_numpy(acts[v]))
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            tot += float(loss.detach()) * len(v)
        torch.save(net.state_dict(), out / "checkpoint.pt")
        print(
            json.dumps(
                {
                    "epoch": ep + 1,
                    "loss": round(tot / n, 4),
                    "seconds": round(time.time() - t0),
                }
            ),
            flush=True,
        )
    torch.save(net.state_dict(), out / "steer.pt")
    return 0


def cost(y, want):
    scale = torch.tensor([SIGHT, FULL])
    move = F.smooth_l1_loss(y[:, :2] / scale, want[:, :2] / scale, beta=0.1)
    return (
        2 * move
        + F.smooth_l1_loss(y[:, 2] / 15, want[:, 2] / 15, beta=0.1)
        + F.binary_cross_entropy_with_logits(y[:, 3], want[:, 3])
    )


@torch.no_grad()
def measure(net, pics, steps, acts) -> dict:
    net.eval()
    y = torch.cat(
        [
            net(tensor(pics[i : i + 256]), torch.from_numpy(steps[i : i + 256]))
            for i in range(0, len(pics), 256)
        ]
    ).numpy()
    off, shut = np.abs(y - acts), acts[:, 3] > 0
    t = time.perf_counter()
    for i in range(20):
        net(tensor(pics[i : i + 1]), torch.from_numpy(steps[i : i + 1]))
    return {"pictures": len(pics), "ahead_off_m": round(float(off[~shut, 0].mean()), 3), "side_off_m": round(float(off[:, 1].mean()), 3),
            "turn_off_deg": round(float(off[:, 2].mean()), 2), "shut_missed": round(float((y[shut, 3] <= 0).mean()), 4),
            "open_taken_for_shut": round(float((y[~shut, 3] > 0).mean()), 4), "ms_per_decision": round((time.perf_counter() - t) * 50, 1)}  # fmt: skip


def check(a) -> int:
    torch.set_num_threads(1)
    net = Steer()
    net.load_state_dict(torch.load(a.net, weights_only=True))
    print(json.dumps(measure(net, *load(a.data))))
    return 0


# ---------------------------------------------------------------------- walking
class Walker:
    """Walks one corridor with the network, ten decisions a second. ``see()`` gives the picture as the network wants it."""

    def __init__(self, game, hand, net, see):
        self.g, self.hand, self.net, self.see = game, hand, net.eval(), see
        self.metres, self.since = 0.0, None  # walked so far; since when W is down
        self.took = []  # seconds between decisions, for the 10-a-second rule

    def walk(self, on_tick=None, start=0.0) -> tuple:
        """(got there, metres it believes it walked). ``start``: how far past the last place it already stands."""
        walked, still, shut, down, t0 = 0.0, 0, 0, None, time.perf_counter()
        pushing, before = 0, []
        next_tick = last = t0
        walked = self.metres = start
        self.since, self.over = None, 0.0
        try:
            while time.perf_counter() - t0 < 2.5:
                pic = self.see()
                with torch.no_grad():
                    ahead, side, turn, wall = self.net(
                        tensor(pic[None]),
                        torch.tensor([walked], dtype=torch.float32),
                    )[0].tolist()
                shut = shut + 1 if wall > 0 else 0
                ahead = min(
                    FULL, ahead - LEAD, CORRIDOR + 0.35 - walked
                )  # brake early; never past the next place
                picture = pic.astype(np.int16)
                if pushing >= 4 and np.abs(picture - before[0]).mean() < 1.0:
                    return (
                        False,
                        walked,
                    )  # it pushes and the picture stands still: it hangs somewhere
                before = [*before[-3:], picture]
                still = still + 1 if ahead < 0.07 and abs(side) < 0.12 else 0
                if on_tick:
                    on_tick(walked, (ahead, side, turn, wall))
                if shut >= 2 or still >= 2:
                    # stopped by the limit, not by what it sees: the rest counts for the next corridor
                    if CORRIDOR + 0.35 - walked < 0.07:
                        self.over = walked - CORRIDOR
                    break
                if abs(turn) > 1.0:
                    yaw, pitch = self.hand.now()
                    self.hand.aim(yaw + turn * 0.6, pitch)
                next_tick = max(next_tick + TICK, time.perf_counter())
                keys = {}
                if ahead >= 0.07 and not shut:
                    keys["w"] = min(1.0, ahead / FULL)
                if abs(side) >= 0.08:
                    keys["d" if side > 0 else "a"] = min(1.0, abs(side) / FULL)
                down = self.press(keys, down or set(), next_tick)
                walked = self.walked()
                pushing = pushing + 1 if "w" in keys else 0
                now = time.perf_counter()
                self.took.append(now - last)
                last = now
        finally:
            for k in down or ():
                self.g.key_up(k)
        return walked - start > CORRIDOR / 2 and shut < 2, walked

    def walked(self) -> float:
        """Metres walked, from how long W was really held (a late tick holds it longer than planned)."""
        now = time.perf_counter()
        if self.since is not None:
            self.metres, self.since = (
                self.metres + FULL * (now - self.since) / TICK,
                now,
            )
        return self.metres

    def w(self, on: bool):
        self.walked()
        self.since = (self.since or time.perf_counter()) if on else None

    def press(self, keys: dict, down: set, until: float) -> set:
        """Hold each key for its share of this tick; a full share stays down into the next one."""
        start = time.perf_counter()
        for k in down - set(keys):
            self.g.key_up(k)
            if k == "w":
                self.w(False)
        for k in set(keys) - down:
            self.g.key_down(k)
            if k == "w":
                self.w(True)
        held = set(keys)
        for k, share in sorted(keys.items(), key=lambda x: x[1]):
            if share < 0.95:
                time.sleep(max(0.0, start + share * TICK - time.perf_counter()))
                self.g.key_up(k)
                held.discard(k)
                if k == "w":
                    self.w(False)
        time.sleep(max(0.0, until - time.perf_counter()))
        return held


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    r = sub.add_parser("record")
    r.add_argument("--seeds", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--pictures", type=int, default=300)
    r.add_argument(
        "--poses",
        help="folder with the spots the network got to (DAgger), one <seed>.jsonl each",
    )
    r.add_argument("--display", default=":96")
    t = sub.add_parser("train")
    t.add_argument("--data", nargs="+", required=True)
    t.add_argument("--eyes", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--epochs", type=int, default=20)
    t.add_argument("--threads", type=int, default=2)
    c = sub.add_parser("check")
    c.add_argument("--data", nargs="+", required=True)
    c.add_argument("--net", required=True)
    a = ap.parse_args(argv)
    return {"record": record, "train": train, "check": check}[a.what](a)


if __name__ == "__main__":
    raise SystemExit(main())
