"""The explore engine plays: picture in, keys and mouse out, its own map in between (docs/explore-engine.md).

    python devtools/explore/maze_play.py --eyes eyes.pt --seeds 31101-31103 --out .dev-data/explore/play --display :95

``Explorer`` gets the game picture, its own key presses and mouse turns, and nothing else. It stops at every place, looks
all four ways, asks its memory where to go, and walks one corridor. Walking is a hand-written rule for now: hold W for
one corridor (they are all 3 m here), then correct with the wall distances its eyes report. ``referee`` is the only part
that knows positions; it starts the run, ends it at the destination and scores it.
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

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "luanti_wood")]
from maze import edge  # noqa: E402
from maze_memory import BACK, STEP, Memory  # noqa: E402

TURN = (
    0.0,
    180.0,
    -90.0,
    90.0,
)  # its own compass: "east" is where it looked at the start; degrees to the right
RIGHT = (3, 2, 0, 1)  # which way is on its right when it looks east, west, north, south
AFTER = 180.0  # seconds a run has left once it holds the destination picture (blocked-way test)
CORRIDOR, SPEED, TO_WALL = (
    3.0,
    4.0,
    1.0,
)  # metres per corridor, walking speed, middle of a place to its wall
TRUST = 7.0  # further away the eyes judge distances too roughly to steer by


def off_middle(metres: float) -> float:
    """How far it stands from the middle of the place, seen from one wall: + = too close to that wall."""
    k = max(0, round((metres - TO_WALL) / CORRIDOR))
    return TO_WALL + CORRIDOR * k - metres


class Explorer:
    def __init__(self, game, eyes, memory=True, seed=0, say=None, legs=None, film=None):
        from player import Hand

        self.g, self.eyes, self.mem = (
            game,
            eyes,
            Memory(alike=0.70, goal_alike=0.75) if memory else None,
        )
        self.hand, self.rnd, self.say = (
            Hand(game, pitch=0.0),
            np.random.default_rng(seed),
            say or (lambda **k: None),
        )
        self.film = film or (
            lambda **k: None
        )  # what the video shows: nothing the player doesn't know
        self.face, self.last, self.looks, self.moved = 0, None, 0, None
        self.hand.start()
        self.over = [
            0.0,
            0.0,
        ]  # metres past the middle of its place, as far as it knows
        self.met = 0  # how often it found a way shut
        self.legs = None
        if legs is not None:  # the learned walker instead of the hand-written rule
            from maze_steer import Walker

            self.legs = Walker(game, self.hand, legs, self.picture)

    # ------------------------------------------------------------------ eyes and hands
    def picture(self):
        from PIL import Image

        return np.asarray(
            Image.fromarray(self.g.shot()).resize((160, 90), Image.BILINEAR)
        )

    def see(self):
        """One glance: look vector, open ahead, metres to the wall."""
        import torch
        from maze_eyes import tensor

        pic = self.picture()
        with torch.no_grad():
            e, o, m = self.eyes(tensor(pic[None]))
        self.looks += 1
        return e[0].numpy(), bool(o[0] > 0), math.exp(float(m[0]))

    def turn(self, way: int):
        yaw = self.hand.now()[0]
        want = TURN[way] + 360 * round((yaw - TURN[way]) / 360)  # the short way round
        self.hand.aim(want, 0.0)
        t = time.time()
        while abs(self.hand.gap()[0]) > 0.6 and time.time() - t < 2:
            time.sleep(0.01)
        time.sleep(0.14)  # until the game shows it
        if way != self.face:
            self.film(event="turn", began=t)
        self.face = way

    def hold(self, key: str, metres: float):
        self.g.key_down(key)
        time.sleep(max(0.05, metres / SPEED + 0.03))
        self.g.key_up(key)

    # ------------------------------------------------------------------ one place, one corridor
    def around(self):
        """Look all four ways, starting where it already looks."""
        got = {}
        order = [self.face, RIGHT[self.face], BACK[self.face], RIGHT[BACK[self.face]]]
        for way in order:
            self.turn(way)
            got[way] = self.see()
        emb = np.concatenate([got[w][0] for w in range(4)])
        return emb, [w for w in range(4) if got[w][1]], [got[w][2] for w in range(4)]

    def side_step(self, way: int, metres):
        """Back to the middle of the corridor it wants to take, judged by the nearer side wall."""
        r, left = RIGHT[way], BACK[RIGHT[way]]
        near = r if metres[r] <= metres[left] else left
        off = off_middle(metres[near])
        if metres[near] < TRUST and abs(off) > 0.2:
            towards_right = (near == left) == (off > 0)
            self.hold("d" if towards_right else "a", min(abs(off), 1.0))

    def walk(self, way: int, metres) -> bool:
        """One corridor. False when the way is closed."""
        self.turn(way)
        if self.legs is not None:
            axis, sign = way // 2, STEP[way][way // 2]
            there, walked = self.legs.walk(start=self.over[axis] * sign)
            self.over = [0.0, 0.0]  # sideways it corrects itself by what it sees
            if there:
                self.over[axis] = self.legs.over * sign
            self.turn(way)  # its compass again, after the small turns on the way
            self.say(event="walked", metres=round(walked, 2), there=there)
            return there
        self.side_step(way, metres)
        _e, is_open, before = self.see()
        for look in (
            7.0,
            -7.0,
        ):  # one wrong look must not shut a way: look again, turned a little (PC review)
            if is_open:
                break
            self.hand.aim(self.hand.now()[0] + look, 0.0)
            time.sleep(0.25)
            is_open = self.see()[1]
            self.turn(way)
        if not is_open:
            return False
        back = metres[BACK[way]]
        off = (
            -off_middle(before)
            if before < TRUST
            else off_middle(back)
            if back < TRUST
            else 0.0
        )
        still = self.picture().astype(np.int16)
        self.hold("w", CORRIDOR + max(-1.2, min(1.2, off)))
        time.sleep(0.15)
        if np.abs(self.picture() - still).mean() < 1.0:
            return False  # the picture did not change: it hangs somewhere
        after = self.see()[2]
        return not (before < TRUST and after > before - 0.7)

    def step(self) -> str:
        """Look, remember, decide, walk one corridor."""
        known = (
            self.mem is not None
            and self.last is not None
            and self.mem.expected() is not None
        )
        if known and self.mem.confirm(
            self.see()[0]
        ):  # as the map says: no need to look all around again
            at = self.mem.places[self.mem.at]
            emb, ways, metres = self.here = (at.emb, sorted(at.ways), [])
        else:
            emb, ways, metres = self.here = getattr(self, "next", None) or self.around()
        self.next = None
        if self.mem is not None:
            if self.mem.at is None or self.mem.came is not None:
                self.mem.arrive(
                    emb, ways, STEP[self.last] if self.last is not None else (0, 0)
                )
            way, why = self.mem.decide()
        else:
            pick = (
                [w for w in ways if self.last is None or w != BACK[self.last]]
                or ways
                or [0, 1, 2, 3]
            )
            way, why = int(self.rnd.choice(pick)), "no map: any open way"
        self.say(
            event="decision",
            why=why,
            way=way,
            ways=ways,
            metres=[round(x, 1) for x in metres],
        )
        if self.mem is not None:
            self.film(event="map", way=way, why=why)
        if way is None:
            return why
        if self.mem is not None:
            self.mem.leave(way)
        to, began = self.mem.expected() if self.mem is not None else None, time.time()
        there = self.walk(way, metres)
        self.film(event="walk", began=began, to=to)
        if there:
            self.last, self.moved = way, 1
        else:
            if self.mem is not None:
                self.mem.blocked()
            self.met += 1
            self.next, self.last, self.moved = self.here, None, 0
            self.say(event="blocked", way=way)
        return why

    def goal(self, picture):
        """The destination picture, seen by its own eyes."""
        import torch
        from maze_eyes import tensor

        with torch.no_grad():
            self.mem is not None and self.mem.set_goal(
                self.eyes(tensor(picture[None]))[0][0].numpy()
            )

    def stop(self):
        self.hand.live = False
        self.g.release_all()


def settled(w, quiet=0.6, at_most=12.0, must=True):
    """The view once the game has loaded it: a sky or an unfinished maze must never become the destination picture.
    At a start (``must`` = False) a plain wall right ahead is fine: then it waits ``at_most`` and starts."""
    t0 = since = time.time()
    last = w.shot()
    while time.time() - t0 < at_most:
        time.sleep(0.2)
        pic = w.shot()
        if (
            np.abs(pic.astype(np.int16) - last.astype(np.int16)).mean() > 1.5
            or pic.std() < 12
        ):
            since = time.time()
        last = pic
        if time.time() - since >= quiet and time.time() - t0 > 1.4:
            return pic
    if must:
        raise RuntimeError("the game never showed the destination")
    return last


def referee(
    w,
    eyes,
    maze,
    memory: bool,
    seconds: float,
    explore: float,
    out: Path,
    legs=None,
    reroute=False,
) -> dict:
    """Start, hand over the destination picture after ``explore`` seconds, end at the destination, score."""
    from PIL import Image

    rnd = np.random.default_rng(maze.seed)
    way = int(
        rnd.choice(
            [
                d
                for d, (dx, dy) in enumerate(STEP)
                if (maze.goal[0] + dx, maze.goal[1] + dy) in maze.open(maze.goal)
            ]
        )
    )
    w.put(maze.goal, way)
    time.sleep(0.6)
    full = settled(w)
    Image.fromarray(full).save(out / f"{maze.seed}-goal.png")
    picture = np.asarray(Image.fromarray(full).resize((160, 90), Image.BILINEAR))
    w.put(maze.start, int(rnd.integers(4)))
    settled(w, at_most=5.0, must=False)  # the clock starts when the player can see
    log = open(out / f"{maze.seed}-{'map' if memory else 'nomap'}.jsonl", "w")
    t0, told, seen, off, places = time.time(), False, set(), [], {}

    def say(**k):
        log.write(json.dumps({"t": round(time.time() - t0, 2), **k}) + "\n")

    film_log = open(out / f"{maze.seed}-{'map' if memory else 'nomap'}-film.jsonl", "w")

    def film(event, began=None, way=None, why=None, **k):
        """For the video: the player's own knowledge only, never a true position (those are in the other file)."""
        now = round(time.time() - t0, 2)
        row = (
            p.mem.snapshot(now, way, why)
            if event == "map"
            else {"t": round(began - t0, 2), "event": event, **k, "until": now}
        )
        film_log.write(json.dumps(row) + "\n")

    p = Explorer(w, eyes, memory, maze.seed, say, legs, film)
    reached, wrong, end, last_cell, wrong_moves = None, 0, "time", None, 0
    walked, last_at, shut, told_at = set(), None, None, None
    try:
        while (t := time.time() - t0) < seconds:
            pos, cell = (
                w.ask("where"),
                w.cell(),
            )  # the referee's own look; the player never gets it
            mx, mz = maze.centre(cell) if cell else (pos["x"], pos["z"])
            off.append(math.hypot(pos["x"] - mx, pos["z"] - mz))
            seen.add(cell)
            if p.moved is not None and None not in (
                cell,
                last_cell,
            ):  # what the player believes against where it is
                real = abs(cell[0] - last_cell[0]) + abs(cell[1] - last_cell[1])
                wrong_moves += real != p.moved
            last_cell = cell
            log.write(
                json.dumps(
                    {
                        "t": round(t, 2),
                        "referee": {
                            "x": round(pos["x"], 2),
                            "z": round(pos["z"], 2),
                            "cell": cell,
                        },
                    }
                )
                + "\n"
            )
            if last_at is not None and cell is not None and cell in maze.open(last_at):
                walked.add(edge(last_at, cell))
            last_at = cell or last_at
            if told and cell == maze.goal:
                reached, end = round(t - told_at, 1), "reached"
                break
            if not told and t >= explore:
                if (
                    reroute
                ):  # its known way must be long enough to close one corridor of it
                    shut = maze.edge_to_block(cell, walked) if cell else None
                    if shut is None and t >= seconds - AFTER:
                        end = "never knew a way"
                        break
                if not reroute or shut:
                    told, told_at = True, t
                    if reroute:
                        w.shut(shut)
                        seconds = t + AFTER
                    p.goal(picture)
            p.step()
            if memory:
                wrong += (
                    places.setdefault(p.mem.at, cell) != cell
                )  # one place of its map = one real place?
    finally:
        p.stop()
        log.close()
        film_log.close()
    t = time.time() - t0
    return {"maze": maze.seed, "map": memory, "end": end, "reached_after_s": reached, "seconds": round(t), "cells_seen": len(seen), "places_on_map": len(p.mem.places) if memory else None,
            "shut": shut, "met_the_wall": p.met, "saw_the_wall": p.mem.seen_shut if memory else None, "found_again": p.mem.found_again if memory else None, "place_mixups": wrong if memory else None, "wrong_moves": wrong_moves, "off_middle_m": round(float(np.mean(off)), 2), "stops": len(off), "legs": "learned" if legs is not None else "rule",
            "ms_between_decisions": round(1000 * float(np.median(p.legs.took))) if p.legs and p.legs.took else None}  # fmt: skip


def main(argv=None) -> int:
    import torch
    from maze import Maze
    from maze_eyes import Eyes
    from maze_world import MazeWorld

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--eyes", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=300)
    ap.add_argument(
        "--explore",
        type=float,
        default=120,
        help="seconds before it gets the destination picture",
    )
    ap.add_argument(
        "--no-map", action="store_true", help="the same eyes and legs without memory"
    )
    ap.add_argument(
        "--legs",
        help="steer.pt: the learned walker (ten decisions a second) instead of the walking rule",
    )
    ap.add_argument(
        "--reroute",
        action="store_true",
        help="blocked-way test: a wall closes its known way at the moment it gets the picture (use --seconds 480)",
    )
    ap.add_argument("--display", default=":95")
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    if seeds[-1] >= 37000:
        raise SystemExit("37xxx are the final's mazes: played once, by the final only")
    torch.set_num_threads(1)
    eyes = Eyes().eval()
    eyes.load_state_dict(torch.load(a.eyes, weights_only=True))
    legs = None
    if a.legs:
        from maze_steer import Steer

        legs = Steer()
        legs.load_state_dict(torch.load(a.legs, weights_only=True))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="explore-play-") as tmp:
        with MazeWorld(
            tmp, Maze(seeds[0]), display=a.display, port=30000 + int(a.display[1:])
        ) as w:
            for s in seeds:
                w.build(Maze(s))
                time.sleep(1.5)
                r = referee(
                    w,
                    eyes,
                    w.maze,
                    not a.no_map,
                    a.seconds,
                    a.explore,
                    out,
                    legs,
                    a.reroute,
                )
                print(json.dumps(r), flush=True)
                with open(out / "results.jsonl", "a") as f:
                    f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
