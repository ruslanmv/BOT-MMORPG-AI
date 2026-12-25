"""The wood player: learned eyes + a hand-written rule, real keys and a real mouse (dev only).

It gets ONE thing from the game: the picture (``game.shot()``). It never reads the development mod. What it knows about
itself is what a person knows: which keys it holds, how far it moved the mouse, and what the pocket bar at the bottom of
the screen looks like.

    look around  ->  walk to the nearest trunk  ->  punch the logs in reach  ->  next tree
"""

from __future__ import annotations

import math
import random
import threading
import time

import numpy as np

COLS, ROWS = 32, 18
TX = math.tan(math.radians(72 / 2)) * 16 / 9  # half width of the view, one block away
TY = math.tan(math.radians(72 / 2))  # half height
DEG_PER_PX = 0.2  # Luanti: mouse_sensitivity 0.2 at the normal field of view
SKY, SOLID, LEAVES, TRUNK, WATER = range(5)
KINDS = ["sky", "solid", "leaves", "trunk", "water"]
U = ((np.arange(COLS) + 0.5) / COLS * 2 - 1)[None, :] * TX
V = (1 - (np.arange(ROWS) + 0.5) / ROWS * 2)[:, None] * TY
MID = (slice(ROWS // 2 - 1, ROWS // 2 + 1), slice(COLS // 2 - 1, COLS // 2 + 1))
AHEAD = (slice(6, 16), slice(12, 20))  # what we would walk into
STEP = (slice(14, 16), slice(13, 19))  # the ground 3 blocks ahead
SIDES = (slice(2, 9), slice(23, 30))
DARK = 28  # a picture darker than this (of 255): we are in a cave
DEEP = -3.7  # there it goes down more than 2 blocks at once: a cliff or a cave

REACH = 3.7  # a hand reaches 4 blocks from the eyes
STOP = 2.1  # walk up to this far from the trunk
PUNCH = 3.5  # seconds one log takes by hand (Minetest Game)
FEET = -1.95  # our feet are 1.6 blocks below our eyes: never dig straight down (you end up in your own hole)
HIGH, LOW = (
    3.35,
    -3.2,
)  # logs between these heights (from the eyes) can be punched from the ground


def cell_angles(pitch_deg: float):
    """For every cell: how far to the right and how high it is (degrees), given how far down we look."""
    p = math.radians(pitch_deg)
    x = np.broadcast_to(U, (ROWS, COLS))
    y, z = -math.sin(p) + V * math.cos(p), math.cos(p) + V * math.sin(p)
    return np.degrees(np.arctan2(x, z)), np.degrees(np.arctan2(y, np.hypot(x, z)))


class Hand(threading.Thread):
    """Moves the mouse smoothly to where the player wants to look (limited speed), one move per game picture.

    The game reads the pointer once per picture and puts it back to the middle. A move that lands between the two is
    lost, and with it our sense of direction. So the next move goes out right after the last one was taken.
    """

    def __init__(self, game, speed=1.0, pitch=0.0):
        super().__init__(daemon=True)
        self.g, self.speed, self.lock = game, speed, threading.Lock()
        self.yaw = 0.0  # degrees turned to the right since the start
        self.pitch = pitch  # degrees looking down
        self.want = (0.0, pitch)
        self.max_speed, self.gain = 260.0, 11.0  # degrees per second, eagerness
        self.live, self.fx, self.fy = True, 0.0, 0.0
        self.frame = 1 / 30  # seconds per game picture, measured while turning
        self.past = [(time.perf_counter(), 0.0, pitch)]

    def aim(self, yaw, pitch):
        with self.lock:
            self.want = (yaw, max(-86.0, min(86.0, pitch)))

    def now(self):
        with self.lock:
            return self.yaw, self.pitch

    def at(self, when):
        """Where we looked at that moment."""
        with self.lock:
            for t, yaw, pitch in reversed(self.past):
                if t <= when:
                    return yaw, pitch
            return self.past[0][1], self.past[0][2]

    def gap(self):
        with self.lock:
            return self.want[0] - self.yaw, self.want[1] - self.pitch

    def run(self):
        taken = time.perf_counter()
        fresh = (
            False  # the game has just taken a move: the safe moment for the next one
        )
        while self.live:
            with self.lock:
                ey, ep = self.want[0] - self.yaw, self.want[1] - self.pitch
            dist = math.hypot(ey, ep)
            if dist < 0.12:
                fresh = False
                time.sleep(0.004)
                continue
            if fresh:
                dt = min(0.12, self.frame) * self.speed
                step = min(dist * (1 - math.exp(-self.gain * dt)), self.max_speed * dt)
                self.fx += ey / dist * step / DEG_PER_PX
                self.fy += ep / dist * step / DEG_PER_PX
                px, py = round(self.fx), round(self.fy)
                h = min(1.0, 250 / max(1, abs(px)), 140 / max(1, abs(py)))
                px, py = round(px * h), round(py * h)
                self.fx, self.fy = self.fx - px, self.fy - py
                if h < 1:
                    self.fx = self.fy = 0.0
                if not (px or py):  # wait for the rest of a pixel
                    time.sleep(0.004)
                    continue
            else:  # find the rhythm of the game with one pixel, which may get lost
                px, py = (
                    ((ey > 0) - (ey < 0), 0)
                    if abs(ey) >= abs(ep)
                    else (0, (ep > 0) - (ep < 0))
                )
            self.g.mouse(px, py)
            while self.live and not self.g.mouse_taken():
                time.sleep(0.0012)
            now = time.perf_counter()
            if fresh:
                self.frame += 0.3 * (min(0.25, now - taken) - self.frame)
            taken, fresh = now, True
            with self.lock:
                self.yaw += px * DEG_PER_PX
                self.pitch += py * DEG_PER_PX
                self.past = [*self.past[-40:], (now, self.yaw, self.pitch)]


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


class Feet:
    """Do we move? Undo our own (known) turn, then compare the picture with the one from a moment ago."""

    W, H = 160, 90
    TO_PX = np.array(
        [[W / (2 * TX), 0, W / 2], [0, -H / (2 * TY), H / 2], [0, 0, 1]], float
    )

    def __init__(self):
        self.past, self.same = [], []

    @staticmethod
    def turn(yaw, pitch):
        a, p = math.radians(yaw), math.radians(pitch)
        y = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
        x = [[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]]
        return np.array(y) @ np.array(x)

    def difference(self, a, b):
        """How much picture b differs from picture a after undoing the turn between them (None: too little overlap)."""
        import cv2

        M = self.TO_PX @ self.turn(*b[2:]).T @ self.turn(*a[2:])
        M = M @ np.linalg.inv(self.TO_PX)
        w = cv2.warpPerspective(a[1], M, (self.W, self.H), borderValue=-1)
        ok = w >= 0
        ok[: int(self.H * 0.3)] = False  # far away things hardly move
        ok[int(self.H * 0.86) :] = False  # pocket bar
        ok[int(self.H * 0.6) :, self.W // 2 :] = False  # our own hand
        best = None
        for dy in range(-3, 4):  # our sense of the turn may be a little off
            for dx in range(-4, 5):
                old = (
                    slice(max(0, dy), self.H + min(0, dy)),
                    slice(max(0, dx), self.W + min(0, dx)),
                )
                new = (
                    slice(max(0, -dy), self.H + min(0, -dy)),
                    slice(max(0, -dx), self.W + min(0, -dx)),
                )
                m = ok[old]
                if m.sum() < 700:
                    continue
                d = float(np.minimum(np.abs(w[old] - b[1][new])[m], 40).mean())
                best = d if best is None else min(best, d)
        return best

    def step(self, rgb, t, yaw, pitch, walking):
        """One look. True when we have been walking for a while and got nowhere."""
        import cv2

        if not walking:
            self.past, self.same = [], []
            return False
        grey = cv2.cvtColor(
            cv2.resize(rgb, (self.W, self.H), interpolation=cv2.INTER_AREA),
            cv2.COLOR_RGB2GRAY,
        )
        now = (t, grey.astype(np.float32), yaw, pitch)
        self.past = [q for q in self.past if t - q[0] < 1.6] + [now]
        old = [q for q in self.past if t - q[0] >= 0.75]
        if old:
            d = self.difference(old[-1], now)
            self.same = self.same[-7:] + [d is not None and d < 6.0]
        return sum(self.same) >= 4


class Pocket:
    """The pocket bar at the bottom of the screen: did something new arrive while we punched?

    The bar is see-through (cracks and wood chips behind it move), but things and their numbers are solid and bright.
    """

    Y, X = np.mgrid[0:24, 0:24]
    THING = (abs(X - 11) < 8.2) & (abs(Y - 10.5) < 9.9 - 0.5 * abs(X - 11))
    AROUND = ~((abs(X - 11) < 9.6) & (abs(Y - 10.5) < 11.5 - 0.5 * abs(X - 11)))
    AROUND[13:, 12:] = False  # the number

    def __init__(self):
        self.ref, self.hits = None, 0

    @staticmethod
    def look(rgb):
        """The first 4 slots, 24 x 24 pixels each (the hand never swings over them)."""
        import cv2

        h, w = rgb.shape[:2]
        k, out = w / 640, []
        for i in range(4):
            x = w / 2 + (i - 4) * 28.8 * k
            rows, cols = (
                slice(int(h - 28 * k), int(h - 4 * k)),
                slice(int(x + 3 * k), int(x + 27 * k)),
            )
            out.append(
                cv2.resize(rgb[rows, cols], (24, 24), interpolation=cv2.INTER_AREA)
            )
        return np.stack(out).astype(np.int16)

    def remember(self, rgb):
        self.ref, self.hits = self.look(rgb), 0

    def new(self, rgb):
        """A number changed, or a thing sits in a slot that was empty."""
        now = self.look(rgb)
        d = np.abs(now - self.ref)
        top, white = d.max(-1), np.maximum(now.min(-1), self.ref.min(-1)) > 130
        number = np.minimum(d.mean(-1), 120) * white * (top > 40)
        thing, around = (
            top[:, self.THING].mean(1),
            top[:, self.AROUND].mean(1),
        )
        return bool(
            (number[:, 13:, 11:].sum((1, 2)) >= 40).any()
            or ((thing > 20) & (around < 0.4 * thing)).any()
        )

    def arrived(self, rgb):
        self.hits = self.hits + 1 if self.ref is not None and self.new(rgb) else 0
        return self.hits >= 2


class Cracks:
    """Does what we punch crack? By hand wood always does and stone never does."""

    def __init__(self):
        self.early, self.late = [], []

    def step(self, rgb, since):
        """None: too early to say. Then True or False."""
        import cv2

        if 0.35 < since < 0.68 or 1.2 < since < 1.53:
            h, w = rgb.shape[:2]
            part = rgb[int(0.415 * h) : int(0.6 * h), int(0.4 * w) : int(0.498 * w)]
            part = cv2.resize(part, (64, 66), interpolation=cv2.INTER_AREA)
            grey = cv2.cvtColor(part, cv2.COLOR_RGB2GRAY).astype(np.float32)
            (self.early if since < 1 else self.late).append(grey)
        if since < 1.53:
            return None
        if not self.early or not self.late:
            return True
        d = np.abs(np.median(self.late, 0) - np.median(self.early, 0))
        return bool(d.mean() > 0.65 or (d > 25).mean() > 0.001)


class WoodPlayer:
    def __init__(self, game, eyes, *, speed=1.0, seed=0):
        from eyes import look

        self.g, self.eyes, self.look_at, self.speed = game, eyes, look, speed
        self.hand, self.keys = Hand(game, speed), Keys(game)
        self.pocket, self.feet, self.rnd = Pocket(), Feet(), random.Random(seed)
        self.mode, self.mode_t = "look around", 0.0
        self.target = None  # (yaw, distance) of the tree we go to
        self.sweep, self.seen = 0, []
        self.walk_yaw, self.lost_t, self.checked = 0.0, 0.0, 0
        self.hit_t, self.sure, self.got = None, 0.0, 0
        self.goal, self.goal_t = None, 0.0  # the log we turn to
        self.closer, self.bad, self.skip_until = 0.0, [], 0.0
        self.cracks, self.dry, self.blind_until = Cracks(), 0, 0.0
        self.stuck_n, self.stuck_until, self.through = 0, 0.0, 0.0
        self.edges, self.dare_until = [], 0.0
        self.last = {}

    def start(self):
        self.g.tap("8")  # an empty pocket slot in the hand: nothing hides the view
        self.hand.start()

    def stop(self):
        self.hand.live = False
        self.keys.hold()

    def go(self, mode, t):
        if mode != self.mode:
            self.mode, self.mode_t = mode, t

    # -- what the eyes say ---------------------------------------------------------------------------------------
    def read(self, rgb):
        # the picture on the screen was drawn about one picture ago
        yaw, pitch = self.hand.at(time.perf_counter() - 1.1 * self.hand.frame)
        P, D = self.look_at(self.eyes, rgb)
        az, el = cell_angles(pitch)
        return {
            "P": P,
            "D": D,
            "az": az,
            "el": el,
            "flat": D * np.cos(np.radians(el)),
            "up": D * np.sin(np.radians(el)),
            "yaw": yaw,
            "pitch": pitch,
            "light": float(rgb[: int(rgb.shape[0] * 0.85) : 4, ::4].mean()),
            "center": int(P[(slice(None), *MID)].mean((1, 2)).argmax()),
            "center_d": float(np.median(D[MID])),
            "center_trunk": float(P[(TRUNK, *MID)].mean()),
        }

    def trees(self, s, t):
        """The best trunk to walk to: (degrees to the right, flat distance, sureness) or None."""
        tr, flat, up = s["P"][TRUNK], s["flat"], s["up"]
        # near: the logs must be in reach from the ground; far: we also climb hills on the way
        ok = (tr > 0.5) & (flat < 45) & (up > -9 - 0.4 * flat)
        ok &= up < np.where(flat < 4, HIGH, HIGH + 0.5 * flat)
        if t < self.skip_until:  # the tree we just finished
            ok &= flat > 3.4
        if not ok.any():
            return None
        best = None
        for i in np.unique(np.nonzero(ok)[1]):
            col = ok[:, i]
            d = float(np.median(np.sort(flat[col, i])[: max(1, int(col.sum() * 0.6))]))
            side = slice(max(0, i - 1), i + 2)
            near = ok[:, side] & (np.abs(flat[:, side] - d) < 1.2 + 0.25 * d)
            sure = float((tr[:, side] * near).sum())
            if sure < (1.3 if d < 18 else 1.8):
                continue
            a = float((s["az"][:, i] * col).sum() / col.sum())
            cost = d + 0.05 * abs(a)
            if self.target is not None:  # stay with the tree we chose
                cost += 0.12 * min(40.0, abs(s["yaw"] + a - self.target[0]))
            if best is None or cost < best[0]:
                best = (cost, a, d, sure)
        return best and best[1:]

    def log_to_punch(self, s, t):
        """The log in reach that is closest to where we look: (yaw, pitch, distance) of its inside, or None."""
        D, tr = s["D"], s["P"][TRUNK]
        ok = (tr > 0.45) & (D < REACH) & (s["up"] > FEET)
        yaw, pitch = s["yaw"] + s["az"], -s["el"]
        self.bad = [b for b in self.bad if t < b[2]]
        for by, bp, _, wide in self.bad:  # tried, and nothing came
            ok &= np.hypot((yaw - by + 180) % 360 - 180, pitch - bp) > wide
        if not ok.any():
            return None
        # 1 inside a log, about 0.5 at its rim: punching the rim misses (above all on a stump seen from above)
        pad = np.pad(tr, 1, mode="edge")
        inside = sum(
            pad[j : j + ROWS, i : i + COLS] for j in range(3) for i in range(3)
        )
        inside = inside / 9
        cost = np.hypot(s["az"], (pitch - s["pitch"]) * 0.8)
        cost = cost + 5.0 * np.maximum(0, D - 2.6) + 30.0 * (1 - inside)
        j, i = np.unravel_index(np.where(ok, cost, 1e9).argmin(), cost.shape)
        near = (
            slice(max(0, j - 2), j + 3),
            slice(max(0, i - 2), i + 3),
        )  # the middle of what is around it
        w = ok[near] * (np.abs(D[near] - D[j, i]) < 0.6) * inside[near] ** 2
        return (
            float((yaw[near] * w).sum() / w.sum()),
            float((pitch[near] * w).sum() / w.sum()),
            float(D[j, i]),
        )

    # -- the rule ------------------------------------------------------------------------------------------------
    def step(self, rgb, t):
        s = self.read(rgb)
        P, D = s["P"], s["D"]
        tree, log, keys = self.trees(s, t), self.log_to_punch(s, t), set()
        water = P[WATER][10:17, 11:21] * (D[10:17, 11:21] < 5)
        wet = float(water.mean()) > 0.3 or float(P[WATER].mean()) > 0.75
        if self.mode == "look around":
            self.look_around(s, t, tree)
        if self.mode == "walk to tree":
            self.walk_to_tree(s, t, tree, log, keys)
        if self.mode == "explore":
            self.explore(s, t, tree, keys)
        if self.mode == "punch":
            self.punch(s, t, rgb, log, keys)
        walking = "w" in keys and self.mode != "punch"
        blocked = self.feet.step(rgb, t, s["yaw"], s["pitch"], walking)
        if walking:
            self.mind_the_way(s, t, blocked, wet, keys)
        self.keys.hold(*keys)
        self.last = {
            "mode": self.mode,
            "keys": sorted(keys),
            "yaw": round(s["yaw"], 1),
            "pitch": round(s["pitch"], 1),
            "center": KINDS[s["center"]],
            "center_dist": round(s["center_d"], 2),
            "center_trunk": round(s["center_trunk"], 2),
            "tree": tree and [round(float(v), 2) for v in tree],
            "log": log and [round(float(v), 2) for v in log],
            "got": self.got,
            "trunk_map": "".join(str(min(9, int(v * 10))) for v in P[TRUNK].ravel()),
        }
        return self.last

    def new_look(self, t, yaw, turn=45):
        self.sweep, self.seen, self.target = 0, [], None
        self.hand.aim(yaw + turn, 3)
        self.go("look around", t)

    def look_around(self, s, t, tree):
        """Turn in steps of 45 degrees until a near tree shows up; after a full turn choose the best way."""
        if tree and tree[1] < 22:
            self.target, self.lost_t = (s["yaw"] + tree[0], tree[1]), t
            self.go("walk to tree", t)
            return
        if abs(self.hand.gap()[0]) > 6:
            return
        P, flat = s["P"], s["flat"]
        leaves = (P[LEAVES] > 0.5) & (flat < 55)
        self.seen.append(
            {
                "yaw": s["yaw"],
                "tree": tree,
                "leaves": float(flat[leaves].min()) if leaves.sum() > 3 else 99.0,
                "open": float(np.minimum(flat, 40)[5:10, 10:22].mean()),
                "water": float(P[WATER][8:].mean()),
                "light": s["light"],
            }
        )
        self.sweep += 1
        if self.sweep <= 8:
            self.hand.aim(s["yaw"] + 45, 3)
        else:
            self.choose_way(t)

    def choose_way(self, t):
        """A far trunk, else toward the nearest leaves, else the most open way."""
        far = [(q["tree"][1], q["yaw"] + q["tree"][0]) for q in self.seen if q["tree"]]
        light = sorted(q["light"] for q in self.seen)
        if light[len(light) // 2] < DARK:  # a cave: walk to the light
            self.walk_yaw = max(self.seen, key=lambda q: q["light"])["yaw"]
            self.blind_until = t + 3.0
            self.go("explore", t)
        elif far:
            d, y = min(far)
            self.target, self.lost_t = (y, d), t + 1.5
            self.go("walk to tree", t)
        else:
            green = min(self.seen, key=lambda q: q["leaves"])
            clear = max(self.seen, key=lambda q: q["open"] - 25 * q["water"])
            self.walk_yaw = (green if green["leaves"] < 50 else clear)["yaw"]
            self.go("explore", t)
        self.sweep, self.seen = 0, []

    def walk_to_tree(self, s, t, tree, log, keys):
        if tree:
            self.lost_t = t
            self.target = (s["yaw"] + tree[0], tree[1])
        if (tree and tree[1] <= STOP) or (log and log[2] < (STOP if tree else 2.6)):
            self.start_punching(t)
            return
        if not tree and t - self.lost_t > 1.2:
            self.new_look(t, s["yaw"])
            return
        yaw, d = self.target
        self.hand.aim(yaw, 5 if d > 5 else 10)
        if abs(yaw - self.hand.now()[0]) < 32:
            keys.add("w")

    def explore(self, s, t, tree, keys):
        if tree and t > self.blind_until:
            self.target, self.lost_t = (s["yaw"] + tree[0], tree[1]), t
            self.go("walk to tree", t)
        elif t - self.mode_t > 6.0:
            self.new_look(t, s["yaw"])
            return
        else:
            self.hand.aim(self.walk_yaw, 4)
        if self.mode != "explore" or abs(self.walk_yaw - s["yaw"]) < 20:
            keys.add("w")

    def start_punching(self, t):
        self.go("punch", t)
        self.hit_t, self.lost_t, self.checked, self.dry = None, t, 0, 0
        self.bad, self.goal = [], None

    def leave(self, s, t):
        """Nothing here gives wood (a cliff can look a bit like bark): turn around and walk away."""
        self.walk_yaw = s["yaw"] + self.rnd.choice([-1, 1]) * self.rnd.uniform(110, 170)
        self.skip_until, self.blind_until, self.target = t + 9, t + 2.5, None
        self.go("explore", t)
        self.mode_t = t - 3.0

    def punch(self, s, t, rgb, log, keys):
        if (
            self.hit_t is not None
        ):  # one log at a time: keep still, keep punching until it is in the pocket
            since = t - self.hit_t
            self.sure += 0.2 * (s["center_trunk"] - self.sure)
            if since > 0.5 and self.pocket.ref is None:
                self.pocket.remember(rgb)
            cracks = self.cracks.step(rgb, since)
            if since > 0.6 and self.pocket.arrived(rgb):
                self.got, self.dry, self.checked = self.got + 1, 0, 0
                self.hit_t, self.lost_t = None, t
            elif since > 0.9 and self.sure < 0.12:  # not a log after all
                self.bad.append((s["yaw"], s["pitch"], t + 6, 11))
                self.hit_t, self.lost_t = None, t
            elif since > PUNCH + 0.7 or (
                cracks is False and (self.dry or self.sure < 0.8)
            ):
                # no crack, nothing came: too far away, or no wood at all
                self.dry += 1
                if self.dry == 1 or s["center_d"] > 3.2:
                    self.closer = t + 0.35
                if self.dry > 1:
                    self.bad.append((s["yaw"], s["pitch"], t + 12, 14))
                self.hit_t, self.lost_t = None, t
                if self.dry >= 4:
                    self.leave(s, t)
                    return
            else:
                keys.add("punch")
                return
        if t < self.closer:
            keys.add("w")
        if self.goal:  # finish the turn to this log before thinking again
            off = math.hypot(self.goal[0] - s["yaw"], self.goal[1] - s["pitch"])
            age = t - self.goal_t
            if off < 3:
                if s["center_trunk"] > 0.4 and s["center_d"] < REACH + 0.5:
                    self.hit_t, self.sure, self.pocket.ref = t, s["center_trunk"], None
                    self.goal, self.cracks = None, Cracks()
                    keys.add("punch")
                    return
                if s["center"] == LEAVES and s["center_d"] < 3.4 and age < 3:
                    self.lost_t = t
                    keys.add("punch")  # leaves in front of the log
                    return
                if age > 0.4:
                    self.bad.append((*self.goal, t + 3, 11))
                    self.goal = None
            elif age > 1.2:
                self.goal = None
            if self.goal:
                return
        if log:
            self.lost_t = t
            self.goal, self.goal_t = (log[0], log[1]), t
            self.hand.aim(log[0], log[1])
        elif t - self.lost_t > 0.3:
            # nothing in reach here: look up, look down, then the next tree
            if self.checked < 2:
                self.checked += 1
                self.lost_t = t + 0.3
                self.hand.aim(s["yaw"], -48 if self.checked == 1 else 42)
            else:
                self.skip_until = t + 8
                self.new_look(t, s["yaw"], turn=0)

    def mind_the_way(self, s, t, blocked, wet, keys):
        """Walking: stay away from deep holes, punch leaves away, jump, walk around what blocks us."""
        deep = s["pitch"] < 15 and float(np.median(s["up"][STEP])) < DEEP
        if deep and t > self.dare_until:
            self.edges = [q for q in self.edges if t - q < 10] + [t]
            if len(self.edges) >= 2:  # down on every side: a hill, so go down
                self.dare_until, self.edges = t + 10, []
            # turn to the side where the ground is higher
            left, right = (float(np.median(s["up"][13:16, c])) for c in SIDES)
            side = (1 if right > left else -1) * self.rnd.uniform(60, 120)
            self.walk_yaw, self.target = s["yaw"] + side, None
            self.blind_until = t + 1.5
            self.go("explore", t)
            self.mode_t = t - 3.5
            keys.discard("w")
            return
        leaves = s["P"][(LEAVES, *AHEAD)] * (s["D"][AHEAD] < 1.9)
        if float(leaves.mean()) > 0.25:
            keys.add("punch")
        if t > self.stuck_until and blocked:
            self.stuck_n += 1
            self.feet = Feet()
            self.stuck_until = t + 1.6
            if self.stuck_n % 3 == 0 or float(leaves.mean()) > 0.1:
                self.through = t + 2.0
            elif self.stuck_n % 4 == 0:  # again and again: another place
                self.leave(s, t)
            else:  # a step to the side, and only then look for trees again
                side = self.rnd.choice([-1, 1]) * self.rnd.uniform(50, 110)
                self.walk_yaw, self.target = s["yaw"] + side, None
                self.blind_until = t + 1.5
                self.go("explore", t)
                self.mode_t = t - 4.2
        if t < self.stuck_until or wet:
            keys.add("space")
        if t < self.through:
            keys.add("punch")


class Baseline:
    """Players without eyes. 'punch': walk forward, punch what is in front, turn when stuck. 'random': random keys."""

    def __init__(self, game, kind, *, speed=1.0, seed=0):
        self.g, self.kind, self.rnd = game, kind, random.Random(seed)
        self.hand, self.keys = Hand(game, speed), Keys(game)
        self.next, self.old, self.now_keys = 0.0, [], set()

    def start(self):
        self.g.tap("8")
        self.hand.start()

    def stop(self):
        self.hand.live = False
        self.keys.hold()

    def step(self, rgb, t):
        yaw, pitch = self.hand.now()
        if self.kind == "random":
            if t >= self.next:
                self.next = t + self.rnd.uniform(0.3, 1.2)
                keys = ("w", "space", "punch")
                self.now_keys = {k for k in keys if self.rnd.random() < 0.5}
                self.hand.aim(yaw + self.rnd.gauss(0, 60), self.rnd.gauss(5, 20))
        else:
            self.now_keys = {"w", "punch"}
            small = rgb[: int(rgb.shape[0] * 0.8) : 9, ::9].astype(np.int16)
            self.old = [(u, im) for u, im in self.old if t - u < 7.0] + [(t, small)]
            # stuck means: no change for longer than one log takes (3.5 s)
            ref = [im for u, im in self.old if t - u >= 5.0]
            if t >= self.next and ref and np.abs(small - ref[-1]).mean() < 1.6:
                turn = self.rnd.choice([-1, 1]) * self.rnd.uniform(60, 150)
                self.hand.aim(yaw + turn, 8)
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
