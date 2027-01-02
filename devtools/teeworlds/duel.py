"""Duels in the arena (see arena.cpp): who plays, on which map, who wins.

    python -m devtools.teeworlds.duel            the scripted fighter against a random mover, practice maps, 24 matches
"""

import ctypes as C
import json
import multiprocessing as mp
import sys

import numpy as np

from devtools.teeworlds.build import LIB, MAPS

PRACTICE = ["dm2", "dm6", "ctf6", "ctf2", "ctf8", "ctf7", "dm8", "ctf1"]
CHECK = ["dm7", "dm1", "ctf3", "dm3"]
HOLD = 2  # one decision every 2 ticks = 0.04 s (4 was too slow even for the scripted fighter: why.py)
POINTS, SECONDS = 10, 300
SCRIPT = "script"


class Arena:
    lib = None

    def __init__(self, name: str, seed: int):
        if Arena.lib is None:
            L = Arena.lib = C.CDLL(str(LIB))
            L.tw_new.restype, L.tw_new.argtypes = C.c_void_p, [C.c_char_p, C.c_int]
            L.tw_step.argtypes = [C.c_void_p] * 3 + [C.c_int] + [C.c_void_p] * 2
            L.tw_script.argtypes = [C.c_void_p, C.c_float, C.c_int]
            L.tw_ask_script.argtypes = [C.c_void_p, C.c_int, C.c_void_p]
            L.tw_free.argtypes = L.tw_reset.argtypes = [C.c_void_p]
        self.h = self.lib.tw_new(str(MAPS / f"{name}.map").encode(), seed)
        if not self.h:
            raise FileNotFoundError(name)
        self.obs = np.zeros((2, self.lib.tw_size()), "f4")
        self.told = np.zeros((2, 6), "f4")  # points, health + armour, x, y, alive, sees the other
        self.act = np.zeros((2, 6), "f4")  # direction, jump, hook, fire, weapon (-1 = keep), angle of the aim
        self.mode = np.zeros(2, "i4")

    def step(self, ticks: int = HOLD) -> None:
        a = (self.h, self.act.ctypes.data, self.mode.ctypes.data, ticks, self.obs.ctypes.data, self.told.ctypes.data)
        self.lib.tw_step(*a)

    def ask(self, side: int) -> np.ndarray:
        """What the scripted fighter would press here (for lessons only)."""
        a = np.zeros(6, "f4")
        self.lib.tw_ask_script(self.h, side, a.ctypes.data)
        return a

    def reset(self) -> None:
        self.lib.tw_reset(self.h)
        self.step(1)

    def close(self) -> None:
        self.lib.tw_free(self.h)


def random_mover(seed: int):
    rng, a = np.random.default_rng(seed), np.zeros(6, "f4")

    def act(_obs):
        if rng.random() < 0.2:
            a[0] = rng.integers(-1, 2)
        a[1:5] = rng.random() < 0.2, rng.random() < 0.3, rng.random() < 0.5, rng.integers(-1, 5)
        a[5] = rng.uniform(-np.pi, np.pi)
        return a

    return act


def match(name: str, seed: int, players) -> dict:
    """players: two of them, each SCRIPT or a function from what it sees to what it presses."""
    g = Arena(name, seed)
    g.mode[:] = [p == SCRIPT for p in players]
    way, last = np.zeros(2), np.zeros((2, 2))
    g.step(1)
    n = SECONDS * 50 // HOLD
    for k in range(n):
        for i, p in enumerate(players):
            if p != SCRIPT:
                g.act[i] = p(g.obs[i])
        g.step()
        move = np.hypot(*(g.told[:, 2:4] - last).T)
        way += np.where(move < 200, move, 0)
        last = g.told[:, 2:4].copy()
        if g.told[:, 0].max() >= POINTS:
            break
    pts = g.told[:, 0].astype(int).tolist()
    g.close()
    return {"map": name, "seed": seed, "points": pts, "s": round((k + 1) * HOLD / 50), "way": (way / 32).round().tolist()}


def _one(job):
    name, seed, side = job
    p = [SCRIPT, random_mover(seed)]
    r = match(name, seed, p if side == 0 else p[::-1])
    return {**r, "side": side, "won": r["points"][side] > r["points"][1 - side] and r["points"][side] > 0}


if __name__ == "__main__":
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    jobs = [(PRACTICE[i % 8], first + i, i % 2) for i in range(24)]
    with mp.get_context("spawn").Pool(3, maxtasksperchild=4) as pool:
        rows = pool.map(_one, jobs, chunksize=1)
    for r in rows:
        print(json.dumps(r))
    print("scripted fighter won", sum(r["won"] for r in rows), "of", len(rows))
