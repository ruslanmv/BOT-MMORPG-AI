"""Tested explorer, part of the app. Do not edit: written by devtools/explore/to_app.py from explore/maze_play.py
at 251e531, the version that passed its final (docs/explore-engine.md)."""

from __future__ import annotations

import math
import time

import numpy as np

from .memory import BACK, STEP, Memory

TURN = (
    0.0,
    180.0,
    -90.0,
    90.0,
)  # its own compass: "east" is where it looked at the start; degrees to the right


RIGHT = (3, 2, 0, 1)  # which way is on its right when it looks east, west, north, south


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
        from .hand import Hand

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
            from .legs import Walker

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

        from .eyes import tensor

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

        from .eyes import tensor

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
