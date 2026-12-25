"""Complete Veloren's own "message" courier quest end to end with a headless player (development only).

Rule and test plan: docs/veloren-quest-task.md. The walking comes from a `walker` (the learned model, the straight-line
baseline or the teacher); everything else here is plain rules and is the same for all of them.
"""

from __future__ import annotations

import heapq
import math
import random
import re
import time

CELL = 32.0  # the world map has one height per 32 m
TALK_M = 4.5


# --------------------------------------------------------------------------- walkers (one decision per observation)
class StraightLine:
    """Baseline: straight at the next route point; jump when the way is blocked or nothing moves."""

    kind = "straight"

    def act(self, o: dict, goal: tuple) -> tuple:
        dx, dy = goal[0] - o["pos"][0], goal[1] - o["pos"][1]
        d = math.hypot(dx, dy) or 1.0
        slow = math.hypot(*o["vel"][:2]) < 1.0
        return dx / d, dy / d, bool((o["wall"] or slow) and (o["ground"] or o["water"]))


class Teacher:
    """Reference and training labels: the path finder Veloren's own villagers walk with."""

    kind = "teacher"

    def __init__(self):
        self.fallback = StraightLine()

    def act(self, o: dict, goal: tuple) -> tuple:
        t = o.get("teacher")
        if not t:
            return self.fallback.act(o, goal)
        d = math.hypot(t[0], t[1])
        if d < 1e-3:
            return 0.0, 0.0, bool(t[2] > 0.5)
        s = max(0.2, min(1.0, t[3]))
        jump = bool(
            (o["ground"] and t[2] > 1.5)
            or (t[4] and random.random() < 0.3)
            or (o["water"] and t[2] > 0.2)
        )
        return t[0] / d * s, t[1] / d * s, jump


# --------------------------------------------------------------------------- the rough route on the world map
def plan_route(alt: dict, sea: float, start: tuple, goal: tuple) -> list:
    """A* over the 32 m map cells: short, avoiding steep ground and open sea. Returns world points incl. the goal."""
    s, g = tuple(int(v // CELL) for v in start), tuple(int(v // CELL) for v in goal)

    def cost(a, b):
        ha, hb = alt.get(a), alt.get(b)
        if ha is None or hb is None:
            return None
        run = CELL * math.dist(a, b)
        c = run * (1 + 6 * max(0.0, abs(hb - ha) / run - 0.35))
        return c * (3.0 if hb <= sea + 1.0 else 1.0)

    best, prev, heap = {s: 0.0}, {}, [(0.0, s)]
    while heap:
        _, c = heapq.heappop(heap)
        if c == g:
            break
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n == c:
                    continue
                w = cost(c, n)
                if w is not None and best[c] + w < best.get(n, 1e18):
                    best[n], prev[n] = best[c] + w, c
                    heapq.heappush(heap, (best[n] + CELL * math.dist(n, g), n))
    if g not in prev and g != s:
        return [tuple(goal)]
    cells = [g]
    while cells[-1] != s:
        cells.append(prev[cells[-1]])
    pts = [((c[0] + 0.5) * CELL, (c[1] + 0.5) * CELL) for c in reversed(cells)][1:-1]
    return [*pts, tuple(goal)]


def arg(text: str, key: str) -> str | None:
    """Value of one argument in a game text: "alias": Content(Plain("Leseph")) or "coins": Nat(150)."""
    m = re.search(
        rf'"{key}": (?:Content\()?(?:Plain\("((?:[^"\\]|\\.)*)"\)|Nat\((\d+)\))', text
    )
    return (m.group(1) if m.group(1) is not None else m.group(2)) if m else None


def should_let_go(o: dict, x: float, y: float) -> bool:
    """Hanging on a wall although the way (x, y) leads down, at most 9 m deep: let go (falls deeper than that hurt)."""
    if (
        o["ground"]
        or o["water"]
        or not str(o["state"]).startswith(("Climb", "Wallrun"))
    ):
        return False
    d = math.hypot(x, y)
    if d < 0.1:
        return False
    ahead = [
        o["h"][(12 + round(t * y / d)) * 25 + 12 + round(t * x / d)] for t in (1, 2)
    ]
    return min(ahead) <= -1 and max(ahead) <= 0 and max(ahead) >= -9


class Player:
    """One character: senses, walks with `walker`, talks."""

    def __init__(self, bot, walker, on_step=None):
        self.bot, self.walker, self.on_step = bot, walker, on_step
        self.log, self.markers, self.names, self.gifts = [], [], {}, []
        self.obs, self.sites = None, []
        self.alt = {}
        self.ground_seen = False
        self.delays = []

    # ---- low level
    def step(self) -> dict | None:
        o = self.bot.wait_obs(6)
        if (
            o and not self.ground_seen
        ):  # a new character floats until the land around it has arrived
            self.ground_seen = max(o["h"]) > -13
            if not self.ground_seen:
                return None
        if o:
            self.obs = o
            self.sites = o["map"] or self.sites
            for s in o["seen"]:
                self.names[s["u"]] = arg(s["name"], "alias") or s["name"]
            if o["dead"]:
                self.bot.send(respawn=True)
        return o

    def heights(self, a: tuple, b: tuple, margin: int = 12) -> tuple:
        x0, x1 = sorted((int(a[0] // CELL), int(b[0] // CELL)))
        y0, y1 = sorted((int(a[1] // CELL), int(b[1] // CELL)))
        cells = [
            [x, y]
            for x in range(x0 - margin, x1 + margin + 1)
            for y in range(y0 - margin, y1 + margin + 1)
        ]
        self.bot.send(alt=cells)
        t0 = time.time()
        while time.time() - t0 < 10:
            for e in self.pump():
                if e["t"] == "alt":
                    return {tuple(c): v for c, v in zip(cells, e["v"]) if v >= 0}, e[
                        "sea"
                    ]
            self.step()
        return {}, 0.0

    def pump(self) -> list:
        ev = self.bot.take()
        for e in ev:
            if e["t"] == "marker":
                self.markers.append(e)
            if e["t"] == "say" and e.get("gift"):
                self.gifts.append(e["gift"])
            if e["t"] != "alt":
                self.log.append({k: v for k, v in e.items() if k != "options"})
        return ev

    # ---- walking
    def walk(
        self,
        goal,
        deadline: float,
        stop=None,
        near: float = 3.0,
        replan_s: float = 25.0,
    ) -> bool:
        """Walk to `goal`: (x, y), (x, y, z) or a function obs -> such a point (None = lost it), for moving people.
        True when within `near` metres (in 3D when the height is known: upstairs is not "arrived") or stop(obs)."""
        o = self.obs or self.step()
        route, i, planned, best, planned_for = None, 0, 0.0, (1e9, time.time()), None
        while o and time.time() < deadline and not self.bot.dead:
            x, y, z = o["pos"]
            g = goal(o) if callable(goal) else goal
            if g is None:
                break
            gz = g[2] if len(g) > 2 else None
            flat = math.hypot(g[0] - x, g[1] - y)
            d = math.hypot(flat, gz - z) if gz is not None else flat
            if d <= near or (stop and stop(o)):
                self.bot.send(mv=[0, 0], jump=False)
                return True
            if (
                flat < 45
            ):  # close: straight to the goal at its own height, no detour over the coarse map
                route, i = [g[:2]], 0
            elif (route is None or planned_for is None or math.dist(planned_for, g[:2]) > 30
                  or (time.time() - best[1] > replan_s and time.time() - planned > replan_s)):  # fmt: skip
                alt, sea = self.heights((x, y), g)
                self.alt = alt or self.alt
                route, i, planned, planned_for = (
                    plan_route(alt, sea, (x, y), g[:2]),
                    0,
                    time.time(),
                    g[:2],
                )
            if d < best[0] - 3:
                best = (d, time.time())
            while (
                i < len(route) - 1 and math.hypot(route[i][0] - x, route[i][1] - y) < 26
            ):
                i += 1
            sub = route[i]
            sz = self.alt.get((int(sub[0] // CELL), int(sub[1] // CELL)), z)
            if i == len(route) - 1 and gz is not None:
                sz = gz
            elif flat < 45:
                sz = z
            a = self.walker.act(o, (sub[0], sub[1], sz))
            if self.on_step:
                self.on_step(o, (sub[0], sub[1], sz), a)
            if "sent" in o:  # how old the picture of the world is when we act on it
                self.delays.append(time.time() - o["sent"])
            if should_let_go(o, a[0], a[1]):
                self.bot.send(letgo=True)
            self.bot.send(
                mv=[a[0], a[1]],
                jump=bool(a[2]),
                sub=[sub[0], sub[1], sz],
                mvz=1.0 if o["water"] else 0.0,
            )
            o = self.step()
            self.pump()
        self.bot.send(mv=[0, 0], jump=False)
        return False

    # ---- talking
    def talk(self, uid: int, choose, timeout: float = 45.0) -> str:
        """Open a dialogue and answer with choose(event) -> response id or None (say goodbye). Returns how it ended."""
        self.pump()
        self.bot.send(interact=uid)
        t0 = last = time.time()
        opened, ack_at = False, None
        while time.time() - t0 < timeout and not self.bot.dead:
            self.step()
            for e in self.pump():
                if e.get("from") != uid:
                    continue
                last, opened, ack_at = time.time(), True, None
                if e["t"] == "say":
                    ack_at = time.time() + 1.6
                elif e["t"] == "ask":
                    r = choose(e)
                    if r is None:
                        self.bot.send(end=uid)
                        return "left"
                    self.bot.send(respond=[uid, r])
                elif e["t"] == "end":
                    return "ended"
            # the game ignores an acknowledgement sent within 1.5 s of the line it belongs to: send it late, repeat it
            if ack_at and time.time() >= ack_at:
                self.bot.send(ack=uid)
                ack_at = time.time() + 0.7
            if time.time() - last > (8 if opened else 5):
                self.bot.send(end=uid)
                return "silent" if not opened else "stalled"
        return "timeout"


def option(e: dict, key: str) -> int | None:
    return next((i for i, text in e["options"] if key in text), None)


# --------------------------------------------------------------------------- the whole quest
def humans(o: dict, within: float) -> list:
    """Living villagers in view, nearest first."""
    h = [s for s in o["seen"] if s["human"] and not s["dead"] and "Npc" in str(s["al"])]
    return sorted(
        (s for s in h if math.hypot(*s["d"][:2]) < within),
        key=lambda s: math.hypot(*s["d"][:2]),
    )


def person(uid: int):
    """Where one villager in view is right now, as a walking goal."""

    def where(o):
        s = next((s for s in o["seen"] if s["u"] == uid), None)
        return tuple(a + b for a, b in zip(o["pos"], s["d"])) if s else None

    return where


def approach(p: Player, uid: int, deadline: float) -> bool:
    """Follow one villager until within talking distance (they walk around, and may be upstairs)."""
    if not p.walk(person(uid), deadline, near=TALK_M - 0.5):
        return False
    g = person(uid)(p.obs)
    if g:
        p.bot.send(look=[a - b for a, b in zip(g, p.obs["pos"])])
    return True


def get_quest(
    p: Player, max_m: float, deadline: float, min_m: float = 0.0
) -> dict | None:
    """Ask villagers for work until one gives a message quest within max_m. Declines everything else."""
    asked, start, strolls = (
        {},
        None,
        0,
    )  # asked[uid]: how often in a row this villager had nothing for us
    while time.time() < deadline and not p.bot.dead:
        o = p.obs or p.step()
        if not o:
            continue
        start = start or tuple(o["pos"][:2])
        near = [
            s
            for s in humans(o, 110)
            if asked.get(s["u"], 0) < 3 and abs(s["d"][2]) < 25
        ]
        near.sort(key=lambda s: (asked.get(s["u"], 0), math.hypot(*s["d"][:2])))
        if not near:  # nobody (left) here: look around the nearest town on the map
            towns = [m for m in p.sites if m[2] == "Town"]
            if towns and strolls % 3 == 0:
                t = min(towns, key=lambda m: math.dist(m[:2], o["pos"][:2]))
                start = (t[0], t[1])
            strolls += 1
            a, r = random.uniform(0, 2 * math.pi), random.uniform(0, 100)
            p.walk((start[0] + r * math.cos(a), start[1] + r * math.sin(a)), min(deadline, time.time() + 90), near=8,
                   stop=lambda o: any(asked.get(s["u"], 0) < 3 for s in humans(o, 60)))  # fmt: skip
            asked = {u: n for u, n in asked.items() if random.random() < 0.8}
            continue
        uid = near[0]["u"]
        if not approach(p, uid, min(deadline, time.time() + 40)):
            asked[uid] = asked.get(uid, 0) + 1
            continue
        got, n_markers, taken = {}, len(p.markers), []

        def choose(e):
            ask = option(e, "dialogue-question-quest_req")
            if ask is not None:
                return None if taken else ask
            if "messenger-ask" in e["msg"]:
                c, name = int(arg(e["msg"], "coins") or 0), arg(e["msg"], "name")
                far = c * 5.0 if c > 150 else 750.0
                got.update(coins=c, name=name, offer=e["msg"][:400])
                if far <= max_m:
                    taken.append(1)
                    return option(e, "common-yes")
            return (
                option(e, "common-no") if option(e, "common-no") is not None else None
            )

        n_log = len(p.log)
        how = p.talk(uid, choose)
        poor = how in ("silent", "timeout") or any(
            "quest-nothing" in str(e.get("msg")) for e in p.log[n_log:]
        )
        asked[uid] = (
            asked.get(uid, 0) + 1 if poor else 0
        )  # someone with paid work is asked again right away
        if taken:
            t0 = time.time()
            while time.time() - t0 < 3:
                p.step()
                p.pump()
            m = [m for m in p.markers[n_markers:] if m["kind"] == "Character"]
            here = tuple(p.obs["pos"][:2])
            # next door proves nothing: ask for another one
            if m and math.dist(here, m[-1]["pos"]) >= min_m:
                return {
                    **got,
                    "giver": uid,
                    "target": tuple(m[-1]["pos"]),
                    "from": here,
                }
    return None


def deliver(p: Player, q: dict, deadline: float) -> bool:
    """Travel to the person, find them by name, tell them. True only when the game handed over the reward."""

    def visible(o):
        return next((s for s in o["seen"] if p.names.get(s["u"]) == q["name"]), None)

    p.walk(q["target"], deadline, stop=visible, near=5)
    ring = 0
    while time.time() < deadline and not p.bot.dead:
        o = p.obs or p.step()
        s = visible(o) if o else None
        if s is None:  # not where the map says: look around in growing circles
            ring += 1
            a = ring * 2.4
            r = min(150.0, 25.0 + 9.0 * ring)
            p.walk((q["target"][0] + r * math.cos(a), q["target"][1] + r * math.sin(a)),
                   min(deadline, time.time() + 40), stop=visible, near=6)  # fmt: skip
            continue
        if not approach(p, s["u"], min(deadline, time.time() + 60)):
            continue
        gifts = len(p.gifts)
        p.talk(s["u"], lambda e: option(e, "dialogue-question-quest-courier-claim"))
        t0 = time.time()
        while len(p.gifts) == gifts and time.time() - t0 < 3:
            p.step()
            p.pump()
        if len(p.gifts) > gifts:
            return True
    return False


def time_limit(q: dict) -> float:
    return max(300.0, 60.0 + math.dist(q["from"], q["target"]) / 2.0)


def enter(p: Player, timeout: float = 60.0) -> bool:
    """Wait until the character stands in the world."""
    t0 = time.time()
    while p.step() is None and time.time() - t0 < timeout and not p.bot.dead:
        pass
    return p.obs is not None and not p.bot.dead


def finish_quest(p: Player, q: dict) -> dict:
    """Travel, find the person, tell them. `won` comes only from the game's own reward."""
    coins0, t1 = p.obs["coins"], time.time()
    won = deliver(p, q, t1 + time_limit(q))
    late = sorted(p.delays or [0])
    return {"won": won, "straight_m": round(math.dist(q["from"], q["target"])), "limit_s": round(time_limit(q)),
            "travel_s": round(time.time() - t1, 1), "reward": p.gifts[-1] if won else None, "person": q["name"],
            "coins": [coins0, p.obs["coins"]], "left_m": round(math.dist(p.obs["pos"][:2], q["target"])),
            "delay_ms": round(1000 * late[int(0.9 * (len(late) - 1))]), "walker": p.walker.kind,
            **({"error": p.bot.dead} if p.bot.dead else {})}  # fmt: skip
