"""The shooter: learned eyes + a hand-written rule, real keys and a real mouse (dev only).

It gets ONE thing from the game: the picture (``game.shot()``). It never reads the development mod. What it knows about itself
is what a person knows: which keys it holds, how far it moved the mouse, how often it shot, and the bars on the screen.

    advance  ->  an enemy: aim at it, check that no friend is in the way, shoot  ->  gone: look where it was, advance
"""

from __future__ import annotations

import math
import random
import threading
import time

import numpy as np

TX = math.tan(math.radians(72 / 2)) * 16 / 9  # half width of the view, one block away
TY = math.tan(math.radians(72 / 2))  # half height
DEG_PER_PX = 0.2  # Luanti: mouse_sensitivity 0.2 at the normal field of view
FRIEND, ENEMY = 1, 2
SKY, WALL, GROUND = range(3)

# the numbers of the rule (tuned on practice games only)
P = dict(
    least=0.40,  # how sure that somebody is there
    enemy_vote=0.62,  # how sure that it is an enemy before the first shot
    votes=2,  # looks at the same person before the first shot
    aim_up=0.22,  # aim this much above the chest, in blocks (toward the head)
    aim_ok=0.24,  # shoot when we are off by less than this many blocks at the target
    friend_gap=0.85,  # keep the line of fire this far from a friend, in blocks
    keep=2.0,  # look for an enemy that disappeared for this long (seconds)
    fight_far=40.0,  # shoot up to this distance
    back_off=7.0,  # walk backwards when an enemy is nearer
    strafe=0.55,  # change the side step this often (seconds)
    lag=0.075,  # from the picture to the click (seconds)
    follow=9.0,  # walk toward a friend that is farther than this
)


def angles(x, y, yaw, pitch):
    """A point on the picture (-1..1) -> the yaw and pitch (degrees, down is plus) to look straight at it."""
    p = math.radians(pitch)
    u, v = x * TX, y * TY
    fwd, up = math.cos(p) + v * math.sin(p), -math.sin(p) + v * math.cos(p)
    return yaw + math.degrees(math.atan2(u, fwd)), -math.degrees(math.atan2(up, math.hypot(u, fwd)))


def turn_to(a, b):
    """Shortest way from a to b in degrees."""
    return (b - a + 180) % 360 - 180


class Hand(threading.Thread):
    """Moves the mouse smoothly to where the player wants to look: 60 small moves a second, with limited speed.

    Luanti 5.8 and newer reads the movement itself (not the place of the pointer), so no move gets lost.
    """

    HZ = 60

    def __init__(self, game, speed=1.0, pitch=0.0):
        super().__init__(daemon=True)
        self.g, self.speed, self.lock = game, speed, threading.Lock()
        self.yaw = 0.0  # degrees turned to the right since the start
        self.pitch = pitch  # degrees looking down
        self.want, self.drift = (0.0, pitch), (0.0, 0.0)
        self.max_speed, self.gain = 420.0, 16.0  # degrees per second, eagerness
        self.live, self.fx, self.fy = True, 0.0, 0.0
        self.past = [(time.perf_counter(), 0.0, pitch)]
        self.nod = False

    def level(self):
        """Look down until it goes no further, then up to level: now we know the pitch again (the game turns the view between rounds)."""
        self.nod = True

    def aim(self, yaw, pitch, drift=(0.0, 0.0)):
        """Look there; ``drift`` (degrees per second) keeps following something that moves."""
        with self.lock:
            self.want, self.drift = (yaw, max(-86.0, min(86.0, pitch))), drift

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
        tick, due = 1 / self.HZ, time.perf_counter()
        while self.live:
            due += tick
            time.sleep(max(0.0, due - time.perf_counter()))
            if time.perf_counter() - due > 0.2:
                due = time.perf_counter()
            dt = tick * self.speed
            if self.nod:
                for _ in range(8):
                    self.g.mouse(0, 125)
                    time.sleep(0.02)
                with self.lock:
                    self.pitch, self.want, self.drift, self.nod = 89.5, (self.yaw, 0.0), (0.0, 0.0), False
                    self.past = [(time.perf_counter(), self.yaw, self.pitch)]
                due = time.perf_counter()
                continue
            with self.lock:
                self.want = (self.want[0] + self.drift[0] * dt, self.want[1] + self.drift[1] * dt)
                ey, ep = self.want[0] - self.yaw, self.want[1] - self.pitch
            dist = math.hypot(ey, ep)
            if dist < 0.1:
                continue
            step = min(dist * (1 - math.exp(-self.gain * dt)), self.max_speed * dt)
            self.fx += ey / dist * step / DEG_PER_PX
            self.fy += ep / dist * step / DEG_PER_PX
            px, py = round(self.fx), round(self.fy)
            if not (px or py):
                continue
            self.fx, self.fy = self.fx - px, self.fy - py
            self.g.mouse(px, py)
            with self.lock:
                self.yaw += px * DEG_PER_PX
                self.pitch += py * DEG_PER_PX
                self.past = [*self.past[-80:], (time.perf_counter(), self.yaw, self.pitch)]


class Keys:
    """Holds exactly the wanted keys: w a s d space."""

    def __init__(self, game):
        self.g, self.held = game, set()

    def hold(self, *names):
        want = set(names)
        for k in self.held - want:
            self.g.key_up(k)
        for k in want - self.held:
            self.g.key_down(k)
        self.held = want


class Trigger:
    """One click is one shot (the pistol needs 0.35 s between two)."""

    CLIP, PAUSE, RELOAD = 17, 0.38, 1.5

    def __init__(self, game, speed=1.0):
        self.g, self.speed, self.left, self.shots, self.next, self.up_at = game, speed, self.CLIP, 0, 0.0, None

    def step(self, t):
        if self.up_at is not None and t >= self.up_at:
            self.g.button(1, False)
            self.g.button(3, False)
            self.up_at = None

    def ready(self, t):
        return t >= self.next and self.up_at is None

    def shoot(self, t):
        self.g.button(1, True)
        self.up_at, self.next = t + 0.05, t + self.PAUSE
        self.left -= 1
        self.shots += 1

    def reload(self, t):
        self.g.button(3, True)
        self.up_at, self.next, self.left = t + 0.05, t + self.RELOAD, self.CLIP


class Someone:
    """A person we have seen: where (yaw, pitch, distance), how it moves, and all votes for its team."""

    def __init__(self, yaw, pitch, dist, vote, t):
        self.yaw, self.pitch, self.dist, self.t, self.first = yaw, pitch, dist, t, t
        self.vyaw, self.vpitch, self.vote, self.n = 0.0, 0.0, vote, 1

    def at(self, t):
        dt = min(0.5, t - self.t)
        return self.yaw + self.vyaw * dt, self.pitch + self.vpitch * dt

    def see(self, yaw, pitch, dist, vote, t):
        dt = max(0.03, t - self.t)
        k = min(1.0, dt / 0.25)
        self.vyaw += k * (turn_to(self.yaw, yaw) / dt - self.vyaw)
        self.vpitch += k * ((pitch - self.pitch) / dt - self.vpitch)
        lim = math.degrees(6.0 / max(2.0, dist))  # nobody runs faster than 6 blocks a second
        self.vyaw = max(-lim, min(lim, self.vyaw))
        self.vpitch = max(-lim, min(lim, self.vpitch))
        self.yaw, self.pitch, self.t = yaw, pitch, t
        self.dist += 0.5 * (dist - self.dist)
        self.vote += (0.5 if self.n < 3 else 0.3) * (vote - self.vote)
        self.n += 1

    def enemy(self):
        return self.vote >= 0.5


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


class Shooter:
    def __init__(self, game, eyes, *, speed=1.0, seed=0, colour_blind=False, numbers=None):
        from eyes import look

        self.p = {**P, **(numbers or {})}
        self.g, self.eyes, self.look_at, self.speed, self.colour_blind = game, eyes, look, speed, colour_blind
        self.hand, self.keys, self.trigger, self.feet = Hand(game, speed), Keys(game), Trigger(game, speed), Feet()
        self.rnd = random.Random(seed)
        self.seen, self.target = [], None
        self.go_yaw, self.new_way, self.stuck_until, self.stuck_n = None, 0.0, 0.0, 0
        self.side, self.side_t = "a", 0.0
        self.hp, self.hurt_t, self.scan = 1.0, -9.0, None
        self.last_fight, self.was_down = -9.0, False
        self.red_since, self.levelled = None, False
        self.round_t, self.no_bar = 0.0, 0

    def start(self):
        self.hand.start()

    def stop(self):
        self.hand.live = False
        self.keys.hold()
        self.trigger.step(1e9)

    # -- the bars on the screen ----------------------------------------------------------------------------------
    @staticmethod
    def health(rgb):
        """Share of the health bar that is filled; None when there is no bar (we are down and wait for the next round)."""
        h, w = rgb.shape[:2]
        k = w / 640
        row = rgb[int(h - 6 * k), int(6 * k) : int(114 * k)].astype(int)
        full = (row[:, 2] > row[:, 0] + 25) & (row[:, 1] > row[:, 0] + 25) & (row[:, 1] > 120)
        return float(full.mean()) if full.mean() > 0.02 else None

    @staticmethod
    def red_clock(rgb):
        """The clock is red (not white) while everybody waits for the next round."""
        h, w = rgb.shape[:2]
        k = w / 640
        a = rgb[int(h - 48 * k) : int(h - 31 * k), int(298 * k) : int(344 * k)].astype(int)
        white = (a.min(2) > 235).mean()
        red = ((a[..., 0] > 150) & (a[..., 1] < 95) & (a[..., 2] < 95)).mean()
        return bool(white < 0.008 and red > 0.03)

    # -- people --------------------------------------------------------------------------------------------------
    def remember(self, people, yaw, pitch, t):
        free = [s for s in self.seen if t - s.t < self.p["keep"]]
        for x, y, h, team, sure, vote in people:
            if sure < self.p["least"]:
                continue
            a, b = angles(x, y, yaw, pitch)
            d = min(60.0, 1.70 / (h * TY))
            vote = 1.0 if self.colour_blind else vote
            best = None
            for s in free:
                sa, sb = s.at(t)
                e = math.hypot(turn_to(sa, a), sb - b)
                near = 2.5 + math.degrees(1.0 / max(1.5, d)) + 6 * min(1.0, t - s.t)
                if e < near and (best is None or e < best[0]) and abs(s.dist - d) < 0.5 * max(s.dist, d) + 1:
                    best = (e, s)
            if best:
                best[1].see(a, b, d, vote, t)
                free.remove(best[1])
            else:
                self.seen.append(Someone(a, b, d, vote, t))
        self.seen = [s for s in self.seen if t - s.t < self.p["keep"]]

    def choose(self, t, yaw):
        """The enemy to fight: near, in front of us, seen just now; stay with the one we have."""
        best = None
        for s in self.seen:
            if not s.enemy() or s.dist > self.p["fight_far"]:
                continue
            c = s.dist + 0.12 * abs(turn_to(yaw, s.yaw)) + 12 * (t - s.t) - (5 if s is self.target else 0)
            if best is None or c < best[0]:
                best = (c, s)
        return best and best[1]

    def friend_in_line(self, yaw, pitch, dist, t):
        """Would a shot in this direction come close to a friend (also a little behind the enemy)?"""
        for s in self.seen:
            if s.enemy() or t - s.t > 0.6 or s.dist > dist + 6:
                continue
            a, b = s.at(t)
            off = math.radians(abs(turn_to(yaw, a))) * s.dist
            high = math.radians(abs(pitch - b)) * s.dist
            if off < self.p["friend_gap"] and high < 1.7:
                return s
        return None

    # -- the rule ------------------------------------------------------------------------------------------------
    def step(self, rgb, t):
        now = time.perf_counter()
        yaw, pitch = self.hand.at(now - 0.03)  # the picture was drawn about one picture ago
        self.trigger.step(t)
        hp = self.health(rgb)
        self.no_bar = self.no_bar + 1 if hp is None else 0
        if self.no_bar == 1:  # one look is no look
            hp = self.hp
        if hp is None:
            self.keys.hold()
            self.seen, self.target, self.scan, self.was_down, self.red_since = [], None, None, True, None
            return {"mode": "down", "keys": [], "yaw": round(yaw, 1), "pitch": round(pitch, 1), "people": []}
        if self.red_clock(rgb):
            self.keys.hold()
            if self.red_since is None:
                self.red_since, self.levelled = t, False
            if not self.levelled and t - self.red_since > 1.5:
                self.levelled = True
                self.hand.level()
            self.seen, self.target, self.scan, self.was_down = [], None, None, True
            return {"mode": "wait", "keys": [], "yaw": round(yaw, 1), "pitch": round(pitch, 1), "people": []}
        self.red_since = None
        if self.was_down:  # a new round
            self.was_down, self.go_yaw, self.trigger.left = False, None, Trigger.CLIP
            self.round_t = t
        if t - self.round_t < 0.7:  # the game puts everybody in place and turns the view back to where it was: keep still
            return {"mode": "ready", "keys": [], "yaw": round(yaw, 1), "pitch": round(pitch, 1), "people": []}
        if hp < self.hp - 0.05:
            self.hurt_t = t
        self.hp = hp
        people, world, far = self.look_at(self.eyes, rgb)
        self.remember(people, yaw, pitch, t)
        self.target = self.choose(t, yaw)
        keys, mode, shot = set(), "advance", False
        if self.target:
            mode, shot = self.fight(t, keys)
            self.last_fight = t
        else:
            self.advance(world, far, yaw, pitch, t, keys)
        walking = "w" in keys and not self.target
        if self.feet.step(rgb, t, yaw, pitch, walking) and t > self.stuck_until:
            self.stuck(yaw, t)
        if t < self.stuck_until or walking and self.step_ahead(world, far):
            keys.add("space")
        self.keys.hold(*keys)
        return {"mode": mode, "keys": sorted(keys), "shot": shot, "yaw": round(yaw, 1), "pitch": round(pitch, 1), "hp": round(hp, 2),
                "clip": self.trigger.left, "people": [[round(float(v), 3) for v in q] for q in people],
                "target": self.target and [round(self.target.yaw - yaw, 1), round(self.target.dist, 1), round(self.target.vote, 2)]}  # fmt: skip

    def fight(self, t, keys):
        s, p = self.target, self.p
        late = t - s.t
        a, b = s.at(t + p["lag"])
        up = math.degrees(p["aim_up"] / max(1.0, s.dist))
        self.hand.aim(self.hand.now()[0] + turn_to(self.hand.now()[0], a), b - up, (s.vyaw, s.vpitch) if late < 0.3 else (0.0, 0.0))
        if late > 0.35:  # it went behind something: go and look
            if late > 0.7 and s.dist > 6:
                keys.add("w")
            return "look for it", False
        yaw, pitch = self.hand.now()
        off = math.hypot(math.radians(turn_to(yaw, a)), math.radians(pitch - (b - up))) * s.dist
        friend = self.friend_in_line(yaw, pitch, s.dist, t)
        if t > self.side_t:  # never stand still in a fight
            self.side, self.side_t = "d" if self.side == "a" else "a", t + p["strafe"] * self.rnd.uniform(0.7, 1.3)
        if friend:  # step away from the friend, so that the line gets free
            self.side = "d" if turn_to(yaw, friend.at(t)[0]) < 0 else "a"
        keys.add(self.side)
        if s.dist < p["back_off"]:
            keys.add("s")
        elif s.dist > 24:
            keys.add("w")
        if self.trigger.left <= 0:
            if self.trigger.ready(t):
                self.trigger.reload(t)
            return "reload", False
        sure = s.n >= p["votes"] and s.vote >= p["enemy_vote"]
        if off < max(p["aim_ok"], 0.004 * s.dist) and sure and not friend and self.trigger.ready(t) and late < 0.2:
            self.trigger.shoot(t)
            return "shoot", True
        return "friend in the way" if friend else "aim", False

    # -- getting around ------------------------------------------------------------------------------------------
    @staticmethod
    def open_ways(world, far):
        """How far one can walk, for each of the 28 columns of the picture."""
        rows = slice(5, 11)  # around eye height, a little above and below
        d = np.minimum(far[rows], 40)
        return np.median(np.sort(d, 0)[:4], 0)

    @staticmethod
    def step_ahead(world, far):
        """Something low right in front of us: jump."""
        low = far[10:13, 11:17]
        return bool(np.median(low) < 1.5 and np.median(far[5:8, 11:17]) > 1.9)

    def advance(self, world, far, yaw, pitch, t, keys):
        if self.trigger.left <= 9 and self.trigger.ready(t) and t - self.last_fight > 0.8:
            self.trigger.reload(t)
        if t - self.hurt_t < 1.2 and self.scan is None:  # somebody shoots at us and we don't see them: turn around
            self.scan = [yaw + 120 * k * self.rnd.choice([1]) for k in (1, 2, 3)]
        if self.scan:
            self.hand.aim(self.scan[0], 0)
            if abs(self.hand.gap()[0]) < 8:
                self.scan.pop(0)
            if not self.scan:
                self.scan, self.hurt_t = None, -9.0
            return
        ways = self.open_ways(world, far)
        u = np.degrees(np.arctan(((np.arange(28) + 0.5) / 28 * 2 - 1) * TX))
        friends = [s for s in self.seen if not s.enemy() and t - s.t < 0.5]
        want = None
        if friends:  # friends know the way to the enemy
            f = max(friends, key=lambda s: s.dist)
            if f.dist > self.p["follow"]:
                want = f.at(t)[0]
        if want is not None:
            self.go_yaw, self.new_way = want, t + 1.5
        elif self.go_yaw is None or t > self.new_way:
            side = -1.0 if self.go_yaw is None else 0.0
            score = np.convolve(np.pad(ways, 2, mode="edge"), np.ones(5) / 5, "valid") - 0.10 * abs(u) + side
            i = int(score.argmax())
            self.go_yaw, self.new_way = yaw + float(u[i]), t + 1.2
            if ways[max(0, i - 1) : i + 2].min() < 2.5:  # a wall everywhere: turn
                self.go_yaw = yaw + self.rnd.choice([-1, 1]) * self.rnd.uniform(80, 150)
        mid = ways[12:16].min()
        look = 14 * math.sin(t * 1.7) if mid > 6 else 0.0  # look left and right on the way
        self.hand.aim(yaw + turn_to(yaw, self.go_yaw + look), 2)
        if abs(turn_to(yaw, self.go_yaw)) < 50:
            keys.add("w")

    def stuck(self, yaw, t):
        self.stuck_n += 1
        self.feet = Feet()
        self.stuck_until = t + 0.9
        if self.stuck_n % 3:
            return  # first just jump
        self.go_yaw = yaw + self.rnd.choice([-1, 1]) * self.rnd.uniform(70, 150)
        self.new_way = t + 1.6


class RandomPlayer:
    """No eyes: walks, turns and shoots at random."""

    def __init__(self, game, *, speed=1.0, seed=0):
        self.hand, self.keys, self.trigger = Hand(game, speed), Keys(game), Trigger(game, speed)
        self.rnd, self.next, self.now_keys = random.Random(seed), 0.0, set()

    start, stop = Shooter.start, Shooter.stop

    def step(self, rgb, t):
        yaw, pitch = self.hand.now()
        self.trigger.step(t)
        if t >= self.next:
            self.next = t + self.rnd.uniform(0.3, 1.2)
            self.now_keys = {k for k in ("w", "w", "a", "d", "space") if self.rnd.random() < 0.45}
            self.hand.aim(yaw + self.rnd.gauss(0, 60), self.rnd.gauss(2, 8))
        shot = False
        if self.trigger.ready(t):
            if self.trigger.left <= 0:
                self.trigger.reload(t)
            elif self.rnd.random() < 0.3:
                self.trigger.shoot(t)
                shot = True
        self.keys.hold(*self.now_keys)
        return {"mode": "random", "keys": sorted(self.now_keys), "shot": shot, "yaw": round(yaw, 1), "pitch": round(pitch, 1), "people": []}
