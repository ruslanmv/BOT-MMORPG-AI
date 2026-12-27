"""Tested explorer, part of the app. Do not edit: written by devtools/explore/to_app.py from explore/maze_steer.py
at 251e531, the version that passed its final (docs/explore-engine.md)."""

from __future__ import annotations

import time

import numpy as np
import torch
from torch import nn

from .eyes import Eyes, tensor

CORRIDOR, TICK, SPEED = 3.0, 0.1, 4.0  # metres, seconds per decision, metres per second


FULL = TICK * SPEED  # the furthest one decision can go


SIGHT = 1.2  # it says how far the next place is, up to this


LEAD = 0.33  # metres it still rolls on between seeing and stopping (measured in the game, 13 corridors)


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
