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
from nav import Map
from steps import Steps

TX = math.tan(math.radians(72 / 2)) * 16 / 9  # half width of the view, one block away
TY = math.tan(math.radians(72 / 2))  # half height
DEG_PER_PX = 0.2  # Luanti: mouse_sensitivity 0.2 at the normal field of view
FRIEND, ENEMY = 1, 2
SKY, WALL, GROUND = range(3)

# the numbers of the rule (tuned on practice games only)
P = dict(
    least=0.40,  # how sure that somebody is there
    sure=0.60,  # how sure (over several looks) before we turn to an enemy
    enemy_vote=0.62,  # how sure that it is an enemy before the first shot
    votes=2,  # looks at the same person before the first shot
    aim_up=0.22,  # aim this much above the chest, in blocks (toward the head)
    aim_ok=0.24,  # shoot when we are off by less than this many blocks at the target
    friend_gap=0.85,  # keep the line of fire this far from a friend, in blocks
    keep=0.9,  # look for an enemy that disappeared for this long (seconds)
    fight_far=40.0,  # shoot up to this distance
    back_off=7.0,  # walk backwards when an enemy is nearer
    strafe=0.55,  # change the side step this often (seconds)
    lag=0.075,  # from the picture to the click (seconds)
    follow=3.5,  # walk toward a friend that is farther than this
    turn=48.0,  # degrees per look when looking around
)


def angles(x, y, yaw, pitch):
    """A point on the picture (-1..1) -> the yaw and pitch (degrees, down is plus) to look straight at it."""
    p = math.radians(pitch)
    u, v = x * TX, y * TY
    fwd, up = math.cos(p) + v * math.sin(p), -math.sin(p) + v * math.cos(p)
    return yaw + math.degrees(math.atan2(u, fwd)), -math.degrees(
        math.atan2(up, math.hypot(u, fwd))
    )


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
                    self.pitch, self.want, self.drift, self.nod = (
                        89.5,
                        (self.yaw, 0.0),
                        (0.0, 0.0),
                        False,
                    )
                    self.past = [(time.perf_counter(), self.yaw, self.pitch)]
                due = time.perf_counter()
                continue
            with self.lock:
                self.want = (
                    self.want[0] + self.drift[0] * dt,
                    self.want[1] + self.drift[1] * dt,
                )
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
                self.past = [
                    *self.past[-80:],
                    (time.perf_counter(), self.yaw, self.pitch),
                ]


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
        self.g, self.speed, self.left, self.shots, self.next, self.up_at = (
            game,
            speed,
            self.CLIP,
            0,
            0.0,
            None,
        )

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

    def __init__(self, yaw, pitch, dist, vote, t, sure=1.0):
        self.sure = sure
        self.yaw, self.pitch, self.dist, self.t, self.first = yaw, pitch, dist, t, t
        self.vyaw, self.vpitch, self.vote, self.n = 0.0, 0.0, vote, 1

    def at(self, t):
        dt = min(0.25, t - self.t)
        return self.yaw + self.vyaw * dt, self.pitch + self.vpitch * dt

    def see(self, yaw, pitch, dist, vote, t, sure=1.0, steady=True):
        self.sure += 0.4 * (sure - self.sure)
        dt = max(0.03, t - self.t)
        k = min(1.0, dt / 0.25)
        if not steady:  # in a fast swing we don't know the direction well enough to tell how somebody moves
            self.vyaw, self.vpitch, k = 0.5 * self.vyaw, 0.5 * self.vpitch, 0.0
        self.vyaw += k * (turn_to(self.yaw, yaw) / dt - self.vyaw)
        self.vpitch += k * ((pitch - self.pitch) / dt - self.vpitch)
        lim = math.degrees(
            4.5 / max(2.0, dist)
        )  # nobody runs faster than this (blocks per second)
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
    def __init__(
        self, game, eyes, *, speed=1.0, seed=0, colour_blind=False, numbers=None
    ):
        from eyes import look

        self.p = {**P, **(numbers or {})}
        self.g, self.eyes, self.look_at, self.speed, self.colour_blind = (
            game,
            eyes,
            look,
            speed,
            colour_blind,
        )
        self.hand, self.keys, self.trigger, self.feet = (
            Hand(game, speed),
            Keys(game),
            Trigger(game, speed),
            Feet(),
        )
        self.rnd = random.Random(seed)
        self.seen, self.target = [], None
        self.stuck_until, self.stuck_n = 0.0, 0
        self.side, self.side_t, self.slide = "a", 0.0, "a"
        self.hp, self.hurt_t = 1.0, -9.0
        self.last_fight, self.was_down = -9.0, False
        self.red_since, self.levelled = None, False
        self.round_t, self.no_bar, self.last_t = 0.0, 0, 0.0
        self.last_rgb, self.last_view, self.gap_s, self.new_at, self.swing = (
            None,
            None,
            0.05,
            time.perf_counter(),
            0.0,
        )
        self.map, self.front, self.fought = Map(), None, False
        self.pushed, self.stuck_t = [], -9.0
        self.steps, self.step_t, self.near_front, self.no_way_t = (
            Steps(),
            0.0,
            (1e9, 0.0),
            -99.0,
        )
        self.peek, self.peek_t = None, 0.0
        self.new_round()

    def new_round(self):
        self.map.back_at_start()
        self.path, self.plan_t, self.turning = [], 0.0, 0.0 if self.front else 360.0
        self.arrived, self.near_front = False, (1e9, 0.0)
        self.steps.reset()
        self.lead, self.lost, self.now_keys, self.stuck_ns = None, None, set(), []
        self.heading = math.degrees(math.atan2(*self.front)) if self.front else None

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
        full = (
            (row[:, 2] > row[:, 0] + 25)
            & (row[:, 1] > row[:, 0] + 25)
            & (row[:, 1] > 120)
        )
        return float(full.mean()) if full.mean() > 0.02 else None

    @staticmethod
    def red_clock(rgb):
        """The clock is red (not white) while everybody waits for the next round."""
        h, w = rgb.shape[:2]
        k = w / 640
        a = rgb[int(h - 48 * k) : int(h - 31 * k), int(298 * k) : int(344 * k)].astype(
            int
        )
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
                if (
                    e < near
                    and (best is None or e < best[0])
                    and abs(s.dist - d) < 0.5 * max(s.dist, d) + 1
                ):
                    best = (e, s)
            if best:
                best[1].see(a, b, d, vote, t, sure, self.swing < 60)
                free.remove(best[1])
            else:
                self.seen.append(Someone(a, b, d, vote, t, sure))
        self.seen = [s for s in self.seen if t - s.t < self.p["keep"]]

    def choose(self, t, yaw):
        """The enemy to fight: near, in front of us, seen just now; stay with the one we have."""
        best = None
        for s in self.seen:
            if not s.enemy() or s.dist > self.p["fight_far"] or s.sure < self.p["sure"]:
                continue
            c = (
                s.dist
                + 0.12 * abs(turn_to(yaw, s.yaw))
                + 12 * (t - s.t)
                - (5 if s is self.target else 0)
            )
            if best is None or c < best[0]:
                best = (c, s)
        return best and best[1]

    def friend_in_line(self, yaw, pitch, dist, t):
        """Would a shot in this direction come close to a friend (also a little behind the enemy)?"""
        for s in self.seen:
            if (
                s is self.target or s.vote >= 0.7 or t - s.t > 0.6 or s.dist > dist + 6
            ):  # not sure about somebody: spare them
                continue
            a, b = s.at(t)
            off = math.radians(abs(turn_to(yaw, a))) * s.dist
            high = math.radians(abs(pitch - b)) * s.dist
            if off < (self.p["friend_gap"] if s.dist > 4 else 0.6) and high < 1.7:
                return s
        return None

    def note(self, t):
        """Where friends and enemies were last, on the map in the head."""
        for s in self.seen:
            if t - s.t > 0.05 or s.n < 2 or s.sure < 0.5:
                continue
            x, z = self.map.place(s.yaw, s.dist)
            if s.enemy():
                if s.sure >= self.p["sure"] and s.n >= 3:
                    self.lost = (x, z, t)
            elif (
                self.lead is None
                or t - self.lead[2] > 1.5
                or math.hypot(x, z) > math.hypot(*self.lead[:2]) - 2
            ):  # the one in front
                if self.lead and 0.2 < t - self.lead[2] < 9 or self.heading is None:
                    self.heading = (
                        math.degrees(math.atan2(x, z))
                        if math.hypot(x, z) > 4
                        else self.heading
                    )
                self.lead = (x, z, t)
                if not self.fought and math.hypot(x, z) > max(
                    8, math.hypot(*(self.front or (0, 0)))
                ):
                    self.front = (x, z)  # for the next rounds: the team went that way

    # -- the rule ------------------------------------------------------------------------------------------------
    def step(self, rgb, t):
        now = time.perf_counter()
        same = self.last_rgb is not None and np.array_equal(
            rgb[40:280:7, ::7], self.last_rgb
        )
        self.last_rgb = rgb[40:280:7, ::7].copy()
        if not same:
            self.gap_s += 0.3 * (
                min(0.12, now - self.new_at) - self.gap_s
            )  # time between two different pictures
            self.new_at = now
        behind = 0.03 + 0.5 * self.gap_s  # the picture is a little old
        yaw, pitch = self.hand.at(now - behind)
        y1 = self.hand.at(now - behind - 0.05)
        self.swing = (
            math.hypot(yaw - y1[0], pitch - y1[1]) / 0.05 / self.speed
        )  # degrees per second while the picture was made
        self.trigger.step(t)
        hp = self.health(rgb)
        self.no_bar = self.no_bar + 1 if hp is None else 0
        if 1 <= self.no_bar <= 7:  # a hit makes the whole screen red for a moment
            hp = self.hp
        if hp is None:
            self.keys.hold()
            self.seen, self.target, self.was_down, self.red_since = [], None, True, None
            return {
                "mode": "down",
                "keys": [],
                "yaw": round(yaw, 1),
                "pitch": round(pitch, 1),
                "people": [],
            }
        if self.red_clock(rgb):
            self.keys.hold()
            if self.red_since is None:
                self.red_since, self.levelled = t, False
            if not self.levelled and t - self.red_since > 1.5:
                self.levelled = True
                self.hand.level()
            self.seen, self.target, self.was_down = [], None, True
            return {
                "mode": "wait",
                "keys": [],
                "yaw": round(yaw, 1),
                "pitch": round(pitch, 1),
                "people": [],
            }
        self.red_since = None
        if self.was_down:  # a new round
            self.was_down, self.trigger.left = False, Trigger.CLIP
            self.round_t = self.last_t = t
            self.new_round()
        if (
            t - self.round_t < 0.7
        ):  # the game puts everybody in place and turns the view back to where it was: keep still
            return {
                "mode": "ready",
                "keys": [],
                "yaw": round(yaw, 1),
                "pitch": round(pitch, 1),
                "people": [],
            }
        if hp < self.hp - 0.05:
            self.hurt_t = t
        self.hp = hp
        if same and self.last_view:
            _, world, far = self.last_view
            people = []
        else:
            people, world, far = self.last_view = self.look_at(self.eyes, rgb)
            self.remember(people, yaw, pitch, t)
        dt = min(0.3, t - self.last_t)
        self.last_t = t
        if not same:
            east, north = self.map.asked(
                self.now_keys, yaw, t - self.step_t if t - self.step_t < 0.3 else dt
            )
            part = self.steps.step(
                t, self.steps.small(rgb), far, yaw, pitch, east, north
            )
            self.map.walk(
                self.now_keys,
                yaw,
                t - self.step_t if t - self.step_t < 0.3 else dt,
                part,
            )
            self.step_t = t
            if "w" in self.now_keys and not self.target and t > self.stuck_until:
                self.pushed.append(
                    (
                        t,
                        math.hypot(east, north),
                        math.hypot(east * part[0], north * part[1]),
                    )
                )
            self.pushed = [q for q in self.pushed if t - q[0] < 1.3]
        if not same and self.swing < 250:
            self.map.see(world, far, yaw, pitch)
        self.note(t)
        self.target = self.choose(t, yaw)
        keys, mode, shot = set(), "advance", False
        if self.target:
            mode, shot = self.fight(t, keys)
            self.last_fight = t
        else:
            mode = self.advance(yaw, t, keys)
        walking = "w" in keys and not self.target
        want, got = sum(q[1] for q in self.pushed), sum(q[2] for q in self.pushed)
        if (
            self.feet.step(rgb, t, yaw, pitch, walking)
            or walking
            and want > 2.0
            and got < 0.3 * want
        ) and t > self.stuck_until:
            self.stuck(yaw, t)
        if t < self.stuck_until and "w" in keys:
            keys |= (
                {"space", self.slide} if t - self.stuck_t > 0.35 else {"space"}
            )  # jump; then slide along the wall to find the gap
        self.keys.hold(*keys)
        self.now_keys = keys
        return {"mode": mode, "keys": sorted(keys), "shot": shot, "yaw": round(yaw, 1), "pitch": round(pitch, 1), "hp": round(hp, 2),
                "clip": self.trigger.left, "at": [round(self.map.x, 1), round(self.map.z, 1)], "people": [[round(float(v), 3) for v in q] for q in people],
                "target": self.target and [round(self.target.yaw - yaw, 1), round(self.target.dist, 1), round(self.target.vote, 2)]}  # fmt: skip

    def fight(self, t, keys):
        s, p = self.target, self.p
        late = t - s.t
        a, b = s.at(t + p["lag"])
        up = math.degrees(p["aim_up"] / max(1.0, s.dist))
        self.hand.aim(
            self.hand.now()[0] + turn_to(self.hand.now()[0], a),
            b - up,
            (s.vyaw, s.vpitch) if late < 0.3 else (0.0, 0.0),
        )
        if (
            late > 0.35
        ):  # it went behind something: wait a moment, then go there (the map knows the place)
            return "look for it", False
        yaw, pitch = self.hand.now()
        off = (
            math.hypot(math.radians(turn_to(yaw, a)), math.radians(pitch - (b - up)))
            * s.dist
        )
        friend = self.friend_in_line(yaw, pitch, s.dist, t)
        if t > self.side_t:  # never stand still in a fight
            self.side, self.side_t = (
                "d" if self.side == "a" else "a",
                t + p["strafe"] * self.rnd.uniform(0.7, 1.3),
            )
        if friend:  # step away from the friend, so that the line gets free
            self.side = "d" if turn_to(yaw, friend.at(t)[0]) < 0 else "a"
        if (
            friend or not self.trigger.ready(t) and self.p["strafe"] > 0
        ):  # step aside between two shots, stand still to shoot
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
        if (
            off < max(p["aim_ok"], 0.004 * s.dist)
            and sure
            and not friend
            and self.trigger.ready(t)
            and late < 0.2
            and self.swing < 150
        ):
            self.trigger.shoot(t)
            self.front, self.fought = (
                self.map.place(s.yaw, s.dist),
                True,
            )  # for the next rounds: here they come from
            return "shoot", True
        return "friend in the way" if friend else "aim", False

    # -- getting around ------------------------------------------------------------------------------------------
    def advance(self, yaw, t, keys):
        if (
            self.trigger.left <= 9
            and self.trigger.ready(t)
            and t - self.last_fight > 0.8
        ):
            self.trigger.reload(t)
        if (
            t - self.hurt_t < 1.2 and self.turning == 0
        ):  # somebody shoots at us and we don't see them: turn around
            self.turning, self.hurt_t = 360.0, -9.0
        if (
            self.turning > 0
            and self.lead
            and t - self.lead[2] < 0.3
            and math.hypot(self.lead[0] - self.map.x, self.lead[1] - self.map.z) > 2.5
        ):
            self.turning, self.path = 0, []  # there they go
        if self.turning > 0:  # one quick look around
            self.turning -= self.p["turn"]
            self.hand.aim(self.hand.now()[0] + self.p["turn"], 0)
            if self.turning <= 0:
                self.turning, self.path = 0, []
            return "look around"
        m = self.map
        goal, mode = None, "explore"
        if (
            self.lost
            and t - self.lost[2] < 6
            and math.hypot(self.lost[0] - m.x, self.lost[1] - m.z) > 2.5
        ):
            goal, mode = self.lost[:2], "hunt"  # an enemy was there
        elif (
            self.lead and t - self.lead[2] < 9
        ):  # friends run to the fight: go where they went
            if math.hypot(self.lead[0] - m.x, self.lead[1] - m.z) > self.p["follow"]:
                goal, mode = self.lead[:2], "follow"
        elif (
            self.front
            and math.hypot(self.front[0] - m.x, self.front[1] - m.z) > 4
            and not self.arrived
        ):
            goal, mode = self.front, "to the front"
            d = math.hypot(self.front[0] - m.x, self.front[1] - m.z)
            if d < self.near_front[0] - 1:
                self.near_front = (d, t)
            elif (
                t - self.near_front[1] > 7
            ):  # we don't get closer: look for another way in
                self.arrived = True
        elif self.front:
            self.arrived = True
        if mode != "to the front":
            self.near_front = (1e9, t)
        if t >= self.plan_t or not self.path:
            self.plan_t = t + 0.6
            self.path = m.way(goal, self.heading) or m.way(None, None)
            end = self.path[-1] if self.path and goal is None else None
            if end and (self.peek is None or math.dist(end, self.peek) > 2.5):
                self.peek, self.peek_t = end, t  # a new corner to look at
            elif end and (
                t - self.peek_t > 1.5 + 0.6 * len(self.path)
                or math.hypot(end[0] - m.x, end[1] - m.z) < 1.6
            ):
                m.tick_off(self.peek)
                m.tick_off(end)
                self.peek = None
        while (
            self.path and math.hypot(self.path[0][0] - m.x, self.path[0][1] - m.z) < 0.9
        ):
            self.path.pop(0)
        if not self.path:
            if goal is None and t - self.no_way_t < 6:
                m.forget_far()
            self.no_way_t = t
            self.turning = 180.0
            return mode
        x, z = self.path[0]
        for q in self.path[1:7]:  # look ahead as far as the way is straight
            if not m.clear(*q):
                break
            x, z = q
        go = math.degrees(math.atan2(x - m.x, z - m.z))
        off = turn_to(yaw, go)
        self.hand.aim(
            self.hand.now()[0]
            + turn_to(self.hand.now()[0], go)
            + (12 * math.sin(t * 2.2) if abs(off) < 15 else 0),
            2,
        )
        if abs(off) < 38:
            keys.add("w")
        return mode

    def stuck(self, yaw, t):
        self.stuck_n += 1
        self.feet, self.pushed, self.stuck_t = Feet(), [], t
        self.stuck_ns = [q for q in self.stuck_ns if t - q < 7] + [t]
        n = len(self.stuck_ns)
        self.stuck_until = (
            t + 0.45 + 0.2 * min(n, 4)
        )  # each time a bit further, once left, once right
        self.slide = {"a": "d", "d": "a"}[self.slide]
        if n >= 4:  # nothing helped: there is something in front of us
            self.map.bumped(yaw)
            self.path, self.stuck_ns = [], []


class RandomPlayer:
    """No eyes: walks, turns and shoots at random."""

    def __init__(self, game, *, speed=1.0, seed=0):
        self.hand, self.keys, self.trigger = (
            Hand(game, speed),
            Keys(game),
            Trigger(game, speed),
        )
        self.rnd, self.next, self.now_keys = random.Random(seed), 0.0, set()

    start, stop = Shooter.start, Shooter.stop

    def step(self, rgb, t):
        yaw, pitch = self.hand.now()
        self.trigger.step(t)
        if t >= self.next:
            self.next = t + self.rnd.uniform(0.3, 1.2)
            self.now_keys = {
                k for k in ("w", "w", "a", "d", "space") if self.rnd.random() < 0.45
            }
            self.hand.aim(yaw + self.rnd.gauss(0, 60), self.rnd.gauss(2, 8))
        shot = False
        if self.trigger.ready(t):
            if self.trigger.left <= 0:
                self.trigger.reload(t)
            elif self.rnd.random() < 0.3:
                self.trigger.shoot(t)
                shot = True
        self.keys.hold(*self.now_keys)
        return {
            "mode": "random",
            "keys": sorted(self.now_keys),
            "shot": shot,
            "yaw": round(yaw, 1),
            "pitch": round(pitch, 1),
            "people": [],
        }
