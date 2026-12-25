"""The wood player: learned eyes + a hand-written rule, real keys and a real mouse (dev only).

It gets ONE thing from the game: the picture (``game.shot()``). It never reads the development mod. What it knows about
itself is what a person knows: which keys it holds and how far it has moved the mouse.

    look around  ->  turn to the nearest trunk  ->  walk to it  ->  punch the logs in reach  ->  next tree
"""

from __future__ import annotations

import math
import random
import threading
import time

import numpy as np

COLS, ROWS = 32, 18
TX, TY = (
    math.tan(math.radians(72 / 2)) * 16 / 9,
    math.tan(math.radians(72 / 2)),
)  # half width / height of the view
DEG_PER_PX = 0.2  # Luanti: mouse_sensitivity 0.2 at the normal field of view
SKY, SOLID, LEAVES, TRUNK, WATER = range(5)
U = ((np.arange(COLS) + 0.5) / COLS * 2 - 1)[None, :] * TX
V = (1 - (np.arange(ROWS) + 0.5) / ROWS * 2)[:, None] * TY

REACH = 3.7  # a hand reaches 4 blocks from the eyes
STOP = 2.1  # walk up to this far from the trunk
PUNCH = 3.5  # seconds one log takes by hand (Minetest Game)
HIGH, LOW = (
    3.35,
    -3.2,
)  # logs between these heights (from the eyes) can be punched once we stand next to the tree


def cell_angles(pitch_deg: float):
    """For every cell: how far to the right (degrees) and how high (degrees) it is, given how far down we look."""
    p = math.radians(pitch_deg)
    x, y, z = (
        np.broadcast_to(U, (ROWS, COLS)),
        -math.sin(p) + V * math.cos(p),
        math.cos(p) + V * math.sin(p),
    )
    return np.degrees(np.arctan2(x, z)), np.degrees(np.arctan2(y, np.hypot(x, z)))


class Hand(threading.Thread):
    """Moves the mouse smoothly to where the player wants to look (60 small moves a second, limited speed)."""

    def __init__(self, game, speed=1.0, pitch=0.0):
        super().__init__(daemon=True)
        self.g, self.speed, self.lock = game, speed, threading.Lock()
        self.yaw = 0.0  # degrees turned to the right since the start
        self.pitch = pitch  # degrees looking down
        self.want = (0.0, pitch)
        self.max_speed, self.gain = (
            260.0,
            11.0,
        )  # degrees per second, how eagerly it closes the gap
        self.live, self.fx, self.fy = True, 0.0, 0.0

    def aim(self, yaw, pitch):
        with self.lock:
            self.want = (yaw, max(-86.0, min(86.0, pitch)))

    def now(self):
        with self.lock:
            return self.yaw, self.pitch

    def gap(self):
        with self.lock:
            return self.want[0] - self.yaw, self.want[1] - self.pitch

    def run(self):
        last = time.perf_counter()
        while self.live:
            time.sleep(1 / 60)
            t = time.perf_counter()
            dt, last = min(0.05, t - last) * self.speed, t
            with self.lock:
                ey, ep = self.want[0] - self.yaw, self.want[1] - self.pitch
                dist = math.hypot(ey, ep)
                if dist < 0.12:
                    continue
                step = min(dist * (1 - math.exp(-self.gain * dt)), self.max_speed * dt)
                self.fx += ey / dist * step / DEG_PER_PX
                self.fy += ep / dist * step / DEG_PER_PX
                px, py = round(self.fx), round(self.fy)
                px, py = max(-120, min(120, px)), max(-70, min(70, py))
                self.fx -= px
                self.fy -= py
                self.yaw += px * DEG_PER_PX
                self.pitch += py * DEG_PER_PX
            self.g.mouse(px, py)


class Keys:
    """Holds exactly the wanted keys: w, space and the left mouse button (punch)."""

    def __init__(self, game):
        self.g, self.held = game, set()

    def hold(self, *names):
        want = set(names)
        for k in self.held - want:
            self.g.button(1, False) if k == "punch" else self.g.key_up(k)
        for k in want - self.held:
            self.g.button(1, True) if k == "punch" else self.g.key_down(k)
        self.held = want


class WoodPlayer:
    def __init__(self, game, eyes, *, speed=1.0, seed=0):
        from eyes import look

        self.g, self.eyes, self.look_at, self.speed = game, eyes, look, speed
        self.hand, self.keys, self.rnd = (
            Hand(game, speed),
            Keys(game),
            random.Random(seed),
        )
        self.mode, self.mode_t = "look around", 0.0
        self.target = None  # (yaw, distance) of the tree we go to
        self.sweep, self.sweep_from, self.seen = 0, 0.0, []
        self.checked, self.lost_t, self.stuck_n, self.stuck_until = 0, 0.0, 0, 0.0
        self.hit_t, self.on, self.closer = (
            None,
            [],
            0.0,
        )  # punching one log since when; is the crosshair on a log?
        self.old, self.walk_yaw, self.punch_through = [], 0.0, 0.0
        self.last = {}

    def start(self):
        self.hand.start()

    def stop(self):
        self.hand.live = False
        self.keys.hold()

    def go(self, mode, t):
        if mode != self.mode:
            self.mode, self.mode_t = mode, t

    # -- what the eyes say -------------------------------------------------------------------------------------------
    def read(self, rgb):
        yaw, pitch = self.hand.now()
        P, D = self.look_at(self.eyes, rgb)
        az, el = cell_angles(pitch)
        flat = D * np.cos(np.radians(el))
        return {"P": P, "D": D, "az": az, "el": el, "flat": flat, "up": D * np.sin(np.radians(el)), "yaw": yaw, "pitch": pitch,
                "kind": P.argmax(0)}  # fmt: skip

    def trees(self, s):
        """The nearest trunk worth walking to: (turn right by, flat distance, sureness) or None."""
        tr = s["P"][TRUNK]
        ok = (tr > 0.5) & (s["up"] < HIGH) & (s["up"] > -9) & (s["flat"] < 45)
        if not ok.any():
            return None
        best = None
        _, is_ = np.nonzero(ok)
        for i in np.unique(is_):
            col = ok[:, i]
            d = float(
                np.median(np.sort(s["flat"][col, i])[: max(1, int(col.sum() * 0.6))])
            )
            near = ok[:, max(0, i - 1) : i + 2] & (
                np.abs(s["flat"][:, max(0, i - 1) : i + 2] - d) < 1.2 + 0.25 * d
            )
            sure = float((tr[:, max(0, i - 1) : i + 2] * near).sum())
            if sure < (1.3 if d < 18 else 1.8):
                continue
            a = float((s["az"][:, i] * col).sum() / col.sum())
            cost = d + 0.05 * abs(a)
            if self.target is not None:
                cost += 0.12 * min(
                    40.0, abs(s["yaw"] + a - self.target[0])
                )  # stay with the tree we chose
            if best is None or cost < best[0]:
                best = (cost, a, d, sure)
        return best and best[1:]

    def log_to_punch(self, s):
        """A trunk cell the hand can reach, the one closest to where we already look: (yaw, pitch, distance) or None."""
        tr = s["P"][TRUNK]
        ok = (tr > 0.45) & (s["D"] < REACH)
        if not ok.any():
            return None
        dy, dp = s["az"], -s["el"] - s["pitch"]
        cost = np.hypot(dy, dp * 0.8) + 5.0 * np.maximum(0, s["D"] - 2.6)
        j, i = np.unravel_index(np.where(ok, cost, 1e9).argmin(), cost.shape)
        a = b = int(i)  # aim at the middle of the log, not at its edge
        while a > 0 and ok[j, a - 1] and abs(s["D"][j, a - 1] - s["D"][j, a]) < 0.5:
            a -= 1
        while (
            b < COLS - 1 and ok[j, b + 1] and abs(s["D"][j, b + 1] - s["D"][j, b]) < 0.5
        ):
            b += 1
        return (
            s["yaw"] + float(s["az"][j, a : b + 1].mean()),
            -float(s["el"][j, a : b + 1].mean()),
            float(s["D"][j, i]),
        )

    def frozen(self, rgb, t, over=0.9):
        """The picture has not changed for a while although we walk: something blocks the way."""
        small = rgb[: int(rgb.shape[0] * 0.8) : 9, ::9].astype(np.int16)
        self.old = [(u, im) for u, im in self.old if t - u < 2.0] + [(t, small)]
        ref = [im for u, im in self.old if t - u >= over]
        return bool(ref) and np.abs(small - ref[-1]).mean() < 1.6

    # -- the rule ----------------------------------------------------------------------------------------------------
    def step(self, rgb, t):
        s = self.read(rgb)
        P, D = s["P"], s["D"]
        c = (slice(ROWS // 2 - 1, ROWS // 2 + 1), slice(COLS // 2 - 1, COLS // 2 + 1))
        center, center_d = (
            int(P[(slice(None), *c)].mean((1, 2)).argmax()),
            float(np.median(D[c])),
        )
        ahead = P[:, 10:17, 11:21]
        wet = (
            float((ahead[WATER] * (D[10:17, 11:21] < 5)).mean()) > 0.3
            or float(P[WATER].mean()) > 0.75
        )
        keys, tree, log = set(), self.trees(s), self.log_to_punch(s)

        if self.mode == "look around":
            gy, _ = self.hand.gap()
            if tree and (tree[1] < 22 or self.sweep >= 8):
                self.target = (s["yaw"] + tree[0], tree[1])
                self.go("walk to tree", t)
            elif abs(gy) < 6:
                leaves = (P[LEAVES] > 0.5) & (s["flat"] < 55)
                self.seen.append((s["yaw"], tree, float(s["flat"][leaves].min()) if leaves.sum() > 3 else 99.0,
                                  float(np.minimum(s["flat"], 40)[5:10, 10:22].mean()), float(P[WATER][8:].mean())))  # fmt: skip
                self.sweep += 1
                if self.sweep <= 8:
                    self.hand.aim(s["yaw"] + 45, 3)
                else:
                    self.choose_way(t)

        if self.mode == "walk to tree":
            if tree:
                self.lost_t = t
                self.target = (s["yaw"] + tree[0], tree[1])
                if tree[1] <= STOP or (log and log[2] < STOP):
                    self.go("punch", t)
                    self.hit_t, self.checked = None, 0
            elif log and log[2] < 2.6:
                self.go("punch", t)
                self.hit_t, self.checked = None, 0
            elif t - self.lost_t > 1.2:
                self.new_look(t, s["yaw"])
            if self.mode == "walk to tree":
                yaw, d = self.target
                self.hand.aim(yaw, 5 if d > 5 else 10)
                if abs(yaw - self.hand.now()[0]) < 32:
                    keys |= {"w"}

        if self.mode == "explore":
            if tree:
                self.target, self.lost_t = (s["yaw"] + tree[0], tree[1]), t
                self.go("walk to tree", t)
            elif t - self.mode_t > 6.0:
                self.new_look(t, s["yaw"])
            self.hand.aim(self.walk_yaw, 4)
            keys |= {"w"}

        if self.mode == "punch":
            on_log = float(P[(TRUNK, *c)].mean()) > 0.45 and center_d < REACH + 0.5
            self.on = self.on[-3:] + [on_log]
            if (
                self.hit_t is not None
            ):  # commit to this log: keep still and keep punching until it is out
                gone = len(self.on) == 4 and not any(self.on)
                if gone or t - self.hit_t > PUNCH + 1.0:
                    if not gone:
                        self.closer = (
                            t + 0.35
                        )  # it should have come out by now: we are too far away
                    self.hit_t, self.lost_t, self.on = None, t, []
                else:
                    keys |= {"punch"}
            if self.hit_t is None:
                if log:
                    self.lost_t = t
                    self.hand.aim(log[0], log[1])
                    gy, gp = log[0] - s["yaw"], log[1] - s["pitch"]
                    if on_log and math.hypot(gy, gp) < 7:
                        self.hit_t, self.on = t, [True]
                        keys |= {"punch"}
                    elif center == LEAVES and center_d < 3.2:
                        keys |= {"punch"}
                    if t < self.closer:
                        keys |= {"w"}
                elif (
                    t - self.lost_t > 0.3
                ):  # nothing in reach here: look up, look down, then the next tree
                    if self.checked < 2:
                        self.checked += 1
                        self.lost_t = t + 0.3
                        self.hand.aim(s["yaw"], -48 if self.checked == 1 else 42)
                    else:
                        self.new_look(t, s["yaw"], turn=0)

        # something blocks the way
        if "w" in keys and "punch" not in keys:
            if t > self.stuck_until and self.frozen(rgb, t):
                self.stuck_n += 1
                self.old = []
                if self.stuck_n % 3 == 0:
                    self.punch_through = t + 2.5
                else:
                    side = self.rnd.choice([-1, 1]) * self.rnd.uniform(50, 110)
                    self.walk_yaw = s["yaw"] + side
                    self.target = None
                    self.go("explore", t - 4.2)
                self.stuck_until = t + 1.6
            if t < self.stuck_until or wet:
                keys |= {"space"}
        else:
            self.old = []
        if t < self.punch_through:
            self.hand.aim(s["yaw"], 14)
            keys |= {"punch", "w"}
        self.keys.hold(*keys)
        self.last = {"mode": self.mode, "keys": sorted(keys), "yaw": round(s["yaw"], 1), "pitch": round(s["pitch"], 1),
                     "center": ["sky", "solid", "leaves", "trunk", "water"][center], "center_dist": round(center_d, 2),
                     "tree": None if not tree else [round(float(v), 2) for v in tree],
                     "log": None if not log else [round(float(v), 2) for v in log],
                     "trunk_map": "".join(str(min(9, int(v * 10))) for v in P[TRUNK].ravel())}  # fmt: skip
        return self.last

    def new_look(self, t, yaw, turn=45):
        self.sweep, self.seen, self.target = 0, [], None
        self.hand.aim(yaw + turn, 3)
        self.go("look around", t)

    def choose_way(self, t):
        """No trunk near after a full turn: a far trunk, else toward the nearest leaves, else the most open way."""
        far = [(q[1][1], q[0] + q[1][0]) for q in self.seen if q[1]]
        if far:
            d, y = min(far)
            self.target, self.lost_t = (y, d), t + 1.5
            self.go("walk to tree", t)
        else:
            lv = min(self.seen, key=lambda q: q[2])
            op = max(self.seen, key=lambda q: q[3] - 25 * q[4])
            self.walk_yaw = (lv if lv[2] < 50 else op)[0]
            self.go("explore", t)
        self.sweep, self.seen = 0, []


class Baseline:
    """Players without eyes: 'punch' walks forward punching what is in front and turns when stuck; 'random' presses at random."""

    def __init__(self, game, kind, *, speed=1.0, seed=0):
        self.g, self.kind, self.rnd = game, kind, random.Random(seed)
        self.hand, self.keys = Hand(game, speed), Keys(game)
        self.next, self.old, self.now_keys = 0.0, [], set()

    def start(self):
        self.hand.start()

    def stop(self):
        self.hand.live = False
        self.keys.hold()

    def step(self, rgb, t):
        yaw, pitch = self.hand.now()
        if self.kind == "random":
            if t >= self.next:
                self.next = t + self.rnd.uniform(0.3, 1.2)
                self.now_keys = {
                    k for k in ("w", "space", "punch") if self.rnd.random() < 0.5
                }
                self.hand.aim(yaw + self.rnd.gauss(0, 60), self.rnd.gauss(5, 20))
        else:
            self.now_keys = {"w", "punch"}
            small = rgb[: int(rgb.shape[0] * 0.8) : 9, ::9].astype(np.int16)
            self.old = [(u, im) for u, im in self.old if t - u < 7.0] + [(t, small)]
            ref = [
                im for u, im in self.old if t - u >= 5.0
            ]  # longer than one log takes (3.5 s)
            if t >= self.next and ref and np.abs(small - ref[-1]).mean() < 1.6:
                self.hand.aim(
                    yaw + self.rnd.choice([-1, 1]) * self.rnd.uniform(60, 150), 8
                )
                self.next, self.old = t + 2.0, []
            elif t < 0.5:
                self.hand.aim(yaw, 8)
        self.keys.hold(*self.now_keys)
        return {
            "mode": self.kind,
            "keys": sorted(self.now_keys),
            "yaw": round(yaw, 1),
            "pitch": round(pitch, 1),
        }
